"""制作有折损：一批只出一部分成品，要凑够数量必须多开批，废料还得记账。

构造参数 ``recipes`` 是 产物 -> {原料: 数量} 的映射，``base`` 是基础材料集合，
``yield_rate`` 为 (0, 1] 内有限数；单批标称 8 件，实际产出为 ``yield_rate * 8``。

实现要点：构造时对配方图做一次拓扑排序（同时校验成环与未声明原料），
随后按拓扑序为每个产物展开 **单批** 的基础材料用量并写入记忆化表
``memo[product] = (单批基础材料, 单批产量)``。之后 ``cost`` / ``batches`` /
``waste`` 都只需要按 ``ceil(qty / 单批产量)`` 乘以单批结果，同一产物只展开一次，
因此深层、大量配方也不会重复递归。
"""

from collections import deque
import math
import numbers


_NOMINAL_BATCH = 8


class RecipeYield:
    """有折损的制作配方展开器。"""

    def __init__(self, recipes, base, yield_rate):
        # 折损率必须是 (0, 1] 内的有限实数。
        if isinstance(yield_rate, bool) or not isinstance(yield_rate, numbers.Real):
            raise ValueError("yield_rate must be a finite number in (0, 1]")
        rate = float(yield_rate)
        if not math.isfinite(rate) or rate <= 0.0 or rate > 1.0:
            raise ValueError("yield_rate must be a finite number in (0, 1]")

        self._yield_rate = rate
        self._batch_output = _NOMINAL_BATCH * rate
        self._base = set(base)
        self._recipes = {product: dict(ingredients)
                         for product, ingredients in recipes.items()}

        # 产物 -> (单批基础材料字典, 单批产量)，同一产物只在构造时展开一次。
        self.memo = {}
        # 材料/产物 -> 链深（基础材料为 0）。
        self._depth = {material: 0 for material in self._base}

        self._build()

    # ------------------------------------------------------------------
    # 构造期：校验 + 拓扑排序 + 记忆化展开
    # ------------------------------------------------------------------
    def _build(self):
        recipes = self._recipes
        base = self._base

        indegree = {product: 0 for product in recipes}
        dependents = {product: [] for product in recipes}

        for product, ingredients in recipes.items():
            for ingredient in ingredients:
                if ingredient in recipes:
                    dependents[ingredient].append(product)
                    indegree[product] += 1
                elif ingredient not in base:
                    raise ValueError(
                        "undeclared ingredient %r in recipe for %r"
                        % (ingredient, product)
                    )

        # Kahn 拓扑排序；仍有未处理节点说明配方成环。
        ready = deque(product for product, degree in indegree.items()
                      if degree == 0)
        order = []
        while ready:
            product = ready.popleft()
            order.append(product)
            for dependent in dependents[product]:
                indegree[dependent] -= 1
                if indegree[dependent] == 0:
                    ready.append(dependent)

        if len(order) != len(recipes):
            raise ValueError("recipe cycle detected")

        # 按拓扑序自底向上展开单批基础材料；每个产物只处理一次。
        for product in order:
            materials = {}
            max_depth = 0
            for ingredient, amount in recipes[product].items():
                if ingredient in recipes:
                    child_materials, child_output = self.memo[ingredient]
                    batches = _ceil_div(amount, child_output)
                    for material, quantity in child_materials.items():
                        materials[material] = (
                            materials.get(material, 0) + quantity * batches
                        )
                    child_depth = self._depth[ingredient]
                else:
                    materials[ingredient] = materials.get(ingredient, 0) + amount
                    child_depth = 0
                if child_depth > max_depth:
                    max_depth = child_depth

            self.memo[product] = (materials, self._batch_output)
            self._depth[product] = max_depth + 1

    # ------------------------------------------------------------------
    # 参数校验
    # ------------------------------------------------------------------
    @staticmethod
    def _check_qty(qty):
        if isinstance(qty, bool) or not isinstance(qty, numbers.Real):
            raise ValueError("qty must be a positive finite number")
        if not math.isfinite(qty) or qty <= 0:
            raise ValueError("qty must be a positive finite number")
        return qty

    def _output_for(self, product):
        if product in self.memo:
            return self.memo[product][1]
        if product in self._base:
            # 基础材料按“单批 1 件、无折损”处理。
            return 1.0
        raise KeyError(product)

    # ------------------------------------------------------------------
    # 公开接口
    # ------------------------------------------------------------------
    def cost(self, product, qty):
        """返回生产 ``qty`` 个 ``product`` 所需的基础材料字典。"""
        qty = self._check_qty(qty)
        if product in self.memo:
            batches = _ceil_div(qty, self.memo[product][1])
            return {material: quantity * batches
                    for material, quantity in self.memo[product][0].items()}
        if product in self._base:
            return {product: qty}
        raise KeyError(product)

    def batches(self, product, qty):
        """返回所需批次数：``ceil(qty / 单批产量)``。"""
        qty = self._check_qty(qty)
        output = self._output_for(product)
        return _ceil_div(qty, output)

    def waste(self, product, qty):
        """返回多生产出来的废料数：``batches * 单批产量 - qty``。"""
        qty = self._check_qty(qty)
        output = self._output_for(product)
        return _ceil_div(qty, output) * output - qty

    def depth(self, product):
        """返回链深；基础材料为 0，直接由基础材料制成的产物为 1。"""
        try:
            return self._depth[product]
        except KeyError:
            raise KeyError(product) from None


def _ceil_div(qty, output):
    """精确的 ``ceil(qty / output)``，并修正浮点误差造成的边界偏差。"""
    quotient = qty / output
    batches = math.ceil(quotient)
    # 浮点除法可能把恰好整除的比值算得略大/略小，做一次邻域修正。
    while batches > 1 and (batches - 1) * output >= qty:
        batches -= 1
    while batches * output < qty:
        batches += 1
    return int(batches)
