from mall.policy.base import Policy


class ShelfFirstPolicy(Policy):
    name = "shelf_first"

    def decide(self, seq, item_id, qty, shelf_qty):
        return min(qty, shelf_qty)


class InventoryOnlyPolicy(Policy):
    name = "inventory_only"

    def decide(self, seq, item_id, qty, shelf_qty):
        return 0
