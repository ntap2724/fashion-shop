from decimal import Decimal

from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

from .forms import CheckoutForm
from .models import Order, OrderItem, Product
from .vnpay import (
    is_valid_secure_hash,
    order_id_from_txn_ref,
)

def product_list(request):
    products = Product.objects.filter(is_active=True)

    context = {
        "products": products,
    }

    return render(request, "catalog/product_list.html", context)


def product_detail(request, slug):
    product = get_object_or_404(
        Product,
        slug=slug,
        is_active=True,
    )

    cart = request.session.get("cart", {})
    cart_count = sum(cart.values())

    context = {
        "product": product,
        "cart_count": cart_count,
    }

    return render(
        request,
        "catalog/product_detail.html",
        context,
    )


def add_to_cart(request, slug):
    if request.method != "POST":
        return redirect("product_detail", slug=slug)

    product = get_object_or_404(
        Product,
        slug=slug,
        is_active=True,
    )

    if product.stock_quantity <= 0:
        return redirect("product_detail", slug=slug)

    cart = request.session.get("cart", {})
    product_id = str(product.id)
    current_quantity = int(cart.get(product_id, 0))

    if current_quantity < product.stock_quantity:
        cart[product_id] = current_quantity + 1

        request.session["cart"] = cart
        request.session.modified = True

    return redirect("product_detail", slug=slug)


def cart_detail(request):
    cart = request.session.get("cart", {})
    product_ids = list(cart.keys())

    products = Product.objects.filter(
        id__in=product_ids,
        is_active=True,
    )

    items = []
    total = Decimal("0")

    for product in products:
        quantity = int(cart.get(str(product.id), 0))
        subtotal = product.price * quantity

        items.append(
            {
                "product": product,
                "quantity": quantity,
                "subtotal": subtotal,
            }
        )

        total += subtotal

    context = {
        "items": items,
        "total": total,
    }

    return render(
        request,
        "catalog/cart_detail.html",
        context,
    )


def checkout(request):
    cart = request.session.get("cart", {})

    if not cart:
        return redirect("cart_detail")

    product_ids = list(cart.keys())

    products = Product.objects.filter(
        id__in=product_ids,
        is_active=True,
    )

    products_by_id = {
        str(product.id): product
        for product in products
    }

    items = []
    display_total = Decimal("0")

    for product_id, raw_quantity in cart.items():
        product = products_by_id.get(str(product_id))

        if product is None:
            continue

        quantity = int(raw_quantity)
        subtotal = product.price * quantity

        items.append(
            {
                "product": product,
                "quantity": quantity,
                "subtotal": subtotal,
            }
        )

        display_total += subtotal

    form = CheckoutForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            locked_products = Product.objects.select_for_update().filter(
                id__in=product_ids,
                is_active=True,
            )

            locked_products_by_id = {
                str(product.id): product
                for product in locked_products
            }

            order_lines = []
            total = Decimal("0")
            has_error = False

            for product_id, raw_quantity in cart.items():
                product = locked_products_by_id.get(str(product_id))
                quantity = int(raw_quantity)

                if product is None:
                    form.add_error(
                        None,
                        "Một sản phẩm trong giỏ không còn được bán.",
                    )
                    has_error = True
                    break

                if quantity < 1:
                    form.add_error(
                        None,
                        "Số lượng sản phẩm không hợp lệ.",
                    )
                    has_error = True
                    break

                if quantity > product.stock_quantity:
                    form.add_error(
                        None,
                        f"Sản phẩm '{product.name}' không đủ tồn kho.",
                    )
                    has_error = True
                    break

                order_lines.append(
                    {
                        "product": product,
                        "quantity": quantity,
                    }
                )

                total += product.price * quantity

            if not has_error:
                order = Order.objects.create(
                    customer_name=form.cleaned_data["customer_name"],
                    email=form.cleaned_data["email"],
                    phone=form.cleaned_data["phone"],
                    shipping_address=form.cleaned_data[
                        "shipping_address"
                    ],
                    status=Order.Status.PENDING,
                    total_amount=total,
                )

                for line in order_lines:
                    product = line["product"]
                    quantity = line["quantity"]

                    OrderItem.objects.create(
                        order=order,
                        product=product,
                        product_name=product.name,
                        unit_price=product.price,
                        quantity=quantity,
                    )

                    product.stock_quantity -= quantity
                    product.save(
                        update_fields=[
                            "stock_quantity",
                            "updated_at",
                        ]
                    )

                request.session["cart"] = {}
                request.session["last_order_id"] = order.id
                request.session.modified = True

                return redirect(
                    "order_success",
                    order_id=order.id,
                )

    context = {
        "form": form,
        "items": items,
        "total": display_total,
    }

    return render(
        request,
        "catalog/checkout.html",
        context,
    )


def order_success(request, order_id):
    order = get_object_or_404(Order, pk=order_id)

    if request.session.get("last_order_id") != order.id:
        return redirect("product_list")

    return render(
        request,
        "catalog/order_success.html",
        {"order": order},
    )


@csrf_exempt
def vnpay_ipn(request):
    if request.method not in {"GET", "POST"}:
        return JsonResponse(
            {
                "RspCode": "99",
                "Message": "Method not allowed",
            },
            status=405,
        )

    if request.method == "GET":
        source = request.GET
    else:
        source = request.POST

    params = source.dict()

    if not settings.VNPAY_TMN_CODE:
        return JsonResponse(
            {
                "RspCode": "99",
                "Message": "Payment is not configured",
            },
            status=503,
        )

    if not settings.VNPAY_HASH_SECRET:
        return JsonResponse(
            {
                "RspCode": "99",
                "Message": "Payment is not configured",
            },
            status=503,
        )

    if params.get("vnp_TmnCode") != settings.VNPAY_TMN_CODE:
        return JsonResponse(
            {
                "RspCode": "97",
                "Message": "Invalid merchant",
            },
        )

    received_hash = params.get("vnp_SecureHash")

    if not is_valid_secure_hash(
        params,
        received_hash,
        settings.VNPAY_HASH_SECRET,
    ):
        return JsonResponse(
            {
                "RspCode": "97",
                "Message": "Invalid signature",
            },
        )

    order_id = order_id_from_txn_ref(
        params.get("vnp_TxnRef")
    )

    if order_id is None:
        return JsonResponse(
            {
                "RspCode": "01",
                "Message": "Order not found",
            },
        )

    try:
        amount = int(params.get("vnp_Amount", ""))
    except (TypeError, ValueError):
        return JsonResponse(
            {
                "RspCode": "04",
                "Message": "Invalid amount",
            },
        )

    with transaction.atomic():
        order = (
            Order.objects
            .select_for_update()
            .filter(pk=order_id)
            .first()
        )

        if order is None:
            return JsonResponse(
                {
                    "RspCode": "01",
                    "Message": "Order not found",
                },
            )

        if order.status != Order.Status.PENDING:
            return JsonResponse(
                {
                    "RspCode": "02",
                    "Message": "Order already confirmed",
                },
            )

        expected_amount = int(
            order.total_amount * 100
        )

        if amount != expected_amount:
            return JsonResponse(
                {
                    "RspCode": "04",
                    "Message": "Invalid amount",
                },
            )

        payment_succeeded = (
            params.get("vnp_ResponseCode") == "00"
            and params.get("vnp_TransactionStatus") == "00"
        )

        if payment_succeeded:
            order.status = Order.Status.PAID
            order.save(
                update_fields=[
                    "status",
                    "updated_at",
                ]
            )

    return JsonResponse(
        {
            "RspCode": "00",
            "Message": "Confirm Success",
        },
    )