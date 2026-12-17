from django.contrib import admin

from .models import Order, OrderItem, Product


admin.site.register(Product)


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    can_delete = False
    readonly_fields = (
        "product",
        "product_name",
        "unit_price",
        "quantity",
    )


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "customer_name",
        "status",
        "total_amount",
        "created_at",
    )

    list_filter = ("status",)

    readonly_fields = (
        "total_amount",
        "created_at",
        "updated_at",
    )

    inlines = [OrderItemInline]