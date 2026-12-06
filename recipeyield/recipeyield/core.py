"""制作有折损：一批只出一部分成品，要凑够数量必须多开批，废料还得记账。

构造参数 ``recipes`` 是 ``产物 -> {原料: 数量}`` 的映射，``base`` 是基础材料
集合，``yield_rate`` 为 ``(0, 1]`` 内的有限数；单批标称 8 件，实际产出为
``yield_rate * 8``。

为了在两千配方、链深五十的规模下仍能快速展开，这里维护一张
「产物 -> (单批基础材料, 单批产量)」的记忆化表。每个产物只递归展开一次，
之后求 ``cost`` 时只需按批次数放大表中的基础材料数量。
"""

import math
import numbers
from fractions import Fraction

#: 每批标称产出件数。
_NOMINAL_BATCH = 8


class RecipeYield:
    """按配方展开基础材料，并处理单批折损、批次取整与废料记账。"""

    def __init__(self, recipes, base, yield_rate):
        """构造并一次性校验配方图（未声明原料、成环都会立即抛 ValueError）。"""
        self._per_batch = self._validate_yield(yield_rate) * _NOMINAL_BATCH
        self._base = set(base)
        # 复制一层，避免外部在构造后修改配方影响记忆化结果。
        self._recipes = {product: dict(materials) for product, materials in recipes.items()}
        # 产物 -> (单批基础材料数量字典, 单批产量)。每个产物只展开一次。
        self._memo = {}
        # 产物 -> 链深（基础材料链深为 0）。
        self._depths = {}
        self._validate_recipes()

    # ------------------------------------------------------------------ 校验
    @staticmethod
    def _validate_yield(yield_rate):
        """校验 yield_rate 是 (0, 1] 内的有限数，返回其精确有理数形式。"""
        if isinstance(yield_rate, bool) or not isinstance(yield_rate, numbers.Real):
            raise ValueError("yield_rate must be a finite number in (0, 1]")
        try:
            rate = Fraction(yield_rate)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("yield_rate must be a finite number in (0, 1]") from exc
        if not (0 < rate <= 1):
            raise ValueError("yield_rate must be in (0, 1]")
        return rate

    def _is_base(self, material):
        return material in self._base

    def _non_base_children(self, product):
        """返回某产物配方中需要继续展开的非基础原料。"""
        return [m for m in self._recipes[product] if m not in self._base]

    def _validate_recipes(self):
        """检查原料是否已声明，并以迭代 DFS 检查环、顺带算出每个产物的链深。"""
        recipes = self._recipes
        base = self._base

        # 第一类非法：配方里出现既不是基础材料、也没有配方声明的原料。
        for product, materials in recipes.items():
            for material in materials:
                if material not in base and material not in recipes:
                    raise ValueError(
                        "undeclared material %r used by recipe %r"
                        % (material, product)
                    )

        white, gray, black = 0, 1, 2
        color = {product: white for product in recipes}
        depths = self._depths

        for root in recipes:
            if color[root] != white:
                continue
            color[root] = gray
            stack = [(root, iter(self._non_base_children(root)))]
            while stack:
                node, children = stack[-1]
                pushed = False
                for child in children:
                    state = color[child]
                    if state == gray:
                        raise ValueError("cycle detected at recipe %r" % (child,))
                    if state == white:
                        color[child] = gray
                        stack.append((child, iter(self._non_base_children(child))))
                        pushed = True
                        break
                if pushed:
                    continue

                # 全部子产物都已完成，计算链深：基础材料按 0 计。
                deepest = 0
                for material in recipes[node]:
                    if material in base:
                        continue
                    child_depth = depths[material]
                    if child_depth > deepest:
                        deepest = child_depth
                depths[node] = deepest + 1
                color[node] = black
                stack.pop()

    # ------------------------------------------------------------ 记忆化展开
    def _ensure_expanded(self, product):
        """返回 ``product`` 的记忆化表项 (单批基础材料, 单批产量)。

        采用迭代后序展开，避免深链触发 Python 递归上限；``_memo`` 保证同一个
        产物只会真正展开一次。
        """
        memo = self._memo
        cached = memo.get(product)
        if cached is not None:
            return cached

        recipes = self._recipes
        base = self._base
        stack = [(product, iter(self._non_base_children(product)))]
        while stack:
            node, children = stack[-1]
            pushed = False
            for child in children:
                if child not in memo:
                    stack.append((child, iter(self._non_base_children(child))))
                    pushed = True
                    break
            if pushed:
                continue

            amounts = {}
            for material, qty in recipes[node].items():
                if material in base:
                    amounts[material] = amounts.get(material, 0) + qty
                else:
                    child_amounts, child_per_batch = memo[material]
                    batches = self._ceil_batches(qty, child_per_batch)
                    for leaf, leaf_qty in child_amounts.items():
                        amounts[leaf] = amounts.get(leaf, 0) + leaf_qty * batches
            memo[node] = (amounts, self._per_batch)
            stack.pop()

        return memo[product]

    # ---------------------------------------------------------------- 小工具
    @staticmethod
    def _ceil_batches(qty, per_batch):
        """ceil(qty / 单批产量)，用精确有理数避免浮点边界误差。"""
        return math.ceil(Fraction(qty) / per_batch)

    @staticmethod
    def _check_qty(qty):
        if isinstance(qty, bool) or not isinstance(qty, numbers.Real):
            raise ValueError("qty must be a positive finite number")
        if qty <= 0:
            raise ValueError("qty must be a positive finite number")
        try:
            if not math.isfinite(qty):
                raise ValueError("qty must be a positive finite number")
        except OverflowError:
            # 超大整数/有理数本身是有限的，只是无法转成 float 检查。
            pass

    def _require_known(self, product):
        if product in self._base or product in self._recipes:
            return
        raise KeyError(product)

    # ------------------------------------------------------------------ 接口
    def cost(self, product, qty):
        """返回制作 ``qty`` 件 ``product`` 所需的基础材料字典。"""
        self._check_qty(qty)
        if product in self._base:
            return {product: qty}
        if product not in self._recipes:
            raise KeyError(product)

        amounts, per_batch = self._ensure_expanded(product)
        batches = self._ceil_batches(qty, per_batch)
        return {material: amount * batches for material, amount in amounts.items()}

    def batches(self, product, qty):
        """返回凑够 ``qty`` 件所需的批次数：ceil(qty / 单批产量)。"""
        self._check_qty(qty)
        self._require_known(product)
        return self._ceil_batches(qty, self._per_batch)

    def waste(self, product, qty):
        """返回多生产出来的废料数：batches * 单批产量 - qty。"""
        self._check_qty(qty)
        self._require_known(product)
        batches = self._ceil_batches(qty, self._per_batch)
        leftover = Fraction(batches) * self._per_batch - Fraction(qty)
        if leftover.denominator == 1:
            return leftover.numerator
        return float(leftover)

    def depth(self, product):
        """返回产物链深；基础材料为 0，未登记产物抛 KeyError。"""
        if product in self._base:
            return 0
        if product not in self._recipes:
            raise KeyError(product)
        return self._depths[product]
