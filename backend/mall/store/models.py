"""PostgreSQL schema (db-schema.md). Money and counts are BIGINT paise / counts; the DB re-checks the identities."""
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Least

Big = models.BigIntegerField


class Item(models.Model):
    item_id = models.CharField(max_length=32, primary_key=True)
    name = models.CharField(max_length=200)
    category = models.CharField(max_length=100)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "item"


DAY_TOTALS = ("refill_cost", "online_pull_cost", "lost_revenue", "total_cost", "refill_count", "units_lost",
              "units_pulled_from_inventory", "walk_in_revenue_captured", "online_revenue", "gross_revenue")
DAY_BASELINE = ("baseline_shelf_first_cost", "baseline_inventory_only_cost", "baseline_total_cost")


class Day(models.Model):
    day_id = models.CharField(max_length=64, primary_key=True)
    status = models.CharField(max_length=10, default="ready")
    events_total = models.IntegerField()
    events_processed = models.IntegerField(default=0)
    walk_in_events = models.IntegerField()
    online_events = models.IntegerField()
    policy = models.CharField(max_length=40)
    plan_ms = models.IntegerField(default=0)
    loaded_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True)
    finished_at = models.DateTimeField(null=True)
    refill_cost = Big(default=0)
    online_pull_cost = Big(default=0)
    lost_revenue = Big(default=0)
    total_cost = Big(default=0)
    refill_count = Big(default=0)
    units_lost = Big(default=0)
    units_pulled_from_inventory = Big(default=0)
    walk_in_revenue_captured = Big(default=0)
    online_revenue = Big(default=0)
    gross_revenue = Big(default=0)
    baseline_shelf_first_cost = Big(default=0)
    baseline_inventory_only_cost = Big(default=0)
    baseline_total_cost = Big(default=0)
    savings_vs_baseline = Big(default=0)  # signed
    series = models.JSONField(default=dict)

    class Meta:
        db_table = "day"
        indexes = [models.Index(fields=["finished_at"], condition=Q(status="finished"), name="day_finished_idx")]
        constraints = [
            models.CheckConstraint(condition=Q(status__in=["ready", "running", "finished"]), name="day_status_valid"),
            models.CheckConstraint(condition=Q(events_processed__gte=0, events_processed__lte=F("events_total")),
                                   name="day_processed_range"),
            models.CheckConstraint(condition=Q(total_cost=F("refill_cost") + F("online_pull_cost") + F("lost_revenue")),
                                   name="day_total_cost_identity"),
            models.CheckConstraint(condition=Q(gross_revenue=F("walk_in_revenue_captured") + F("online_revenue")),
                                   name="day_gross_revenue_identity"),
            models.CheckConstraint(
                condition=Q(baseline_total_cost=Least("baseline_shelf_first_cost", "baseline_inventory_only_cost")),
                name="day_baseline_is_min"),
            models.CheckConstraint(condition=Q(savings_vs_baseline=F("baseline_total_cost") - F("total_cost")),
                                   name="day_savings_identity"),
            models.CheckConstraint(condition=Q(status="finished", finished_at__isnull=False)
                                   | (~Q(status="finished") & Q(finished_at__isnull=True)), name="day_finished_at"),
            models.CheckConstraint(condition=Q(**{f"{f}__gte": 0 for f in DAY_TOTALS + DAY_BASELINE}),
                                   name="day_non_negative"),
        ]


class DayItem(models.Model):
    day = models.ForeignKey(Day, on_delete=models.CASCADE, related_name="items")
    item = models.ForeignKey(Item, on_delete=models.RESTRICT)
    unit_price_paise = Big()
    initial_shelf_qty = models.IntegerField()
    refill_cost_per_unit_paise = Big()
    online_pull_cost_per_unit_paise = Big()
    shelf_qty = models.IntegerField()
    refill_count = Big(default=0)
    units_lost = Big(default=0)
    lost_revenue = Big(default=0)
    units_pulled = Big(default=0)
    pull_cost = Big(default=0)
    refill_cost = Big(default=0)

    STATS = ("shelf_qty", "refill_count", "units_lost", "lost_revenue", "units_pulled", "pull_cost", "refill_cost")

    class Meta:
        db_table = "day_item"
        constraints = [
            models.UniqueConstraint(fields=["day", "item"], name="day_item_unique"),
            models.CheckConstraint(condition=Q(unit_price_paise__gte=1, initial_shelf_qty__gte=1,
                                               refill_cost_per_unit_paise__gte=1,
                                               online_pull_cost_per_unit_paise__gte=1), name="day_item_params_positive"),
            models.CheckConstraint(condition=Q(shelf_qty__gte=1, shelf_qty__lte=F("initial_shelf_qty")),
                                   name="day_item_shelf_range"),
            models.CheckConstraint(condition=Q(refill_count__gte=0, units_lost__gte=0, lost_revenue__gte=0,
                                               units_pulled__gte=0, pull_cost__gte=0, refill_cost__gte=0),
                                   name="day_item_stats_non_negative"),
        ]


class Event(models.Model):
    day = models.ForeignKey(Day, on_delete=models.CASCADE, related_name="events")
    seq = models.IntegerField()
    ts = models.IntegerField()
    type = models.CharField(max_length=8)
    order_id = models.CharField(max_length=64)
    cost = Big()

    class Meta:
        db_table = "event"
        constraints = [
            models.UniqueConstraint(fields=["day", "seq"], name="event_day_seq_unique"),
            models.CheckConstraint(condition=Q(type__in=["walk_in", "online"]), name="event_type_valid"),
        ]


class EventLine(models.Model):
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="lines")
    line_no = models.SmallIntegerField()
    item = models.ForeignKey(Item, on_delete=models.RESTRICT)
    qty = models.IntegerField()
    from_shelf = models.IntegerField(null=True)  # online only
    sold = models.BooleanField(null=True)        # walk-in only
    shelf_after = models.IntegerField()
    refilled = models.BooleanField()
    line_cost = Big()

    class Meta:
        db_table = "event_line"
        constraints = [
            models.UniqueConstraint(fields=["event", "line_no"], name="event_line_unique"),
            models.CheckConstraint(condition=~Q(from_shelf__isnull=False, sold__isnull=False),
                                   name="event_line_one_kind"),
            models.CheckConstraint(condition=Q(from_shelf__isnull=True)
                                   | Q(from_shelf__gte=0, from_shelf__lte=F("qty")), name="event_line_from_shelf_range"),
            models.CheckConstraint(condition=Q(qty__gte=1), name="event_line_qty_positive"),
        ]
