from datetime import datetime, timedelta
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
from database import update_subscription, get_user, update_balance, is_subscription_active  
from messages import get_subscription_menu_text
from profile import get_profile_keyboard, show_profile
from state import last_bot_messages, message_history, chat_histories
from shared import get_bot

PRICES = {
    'tier1': 300,
    'tier2': 500,
    'tier3': 700
}

DURATIONS = {
    'tier1': 30,
    'tier2': 30,
    'tier3': 30
}

def get_subscriptions_keyboard(user_id: int) -> InlineKeyboardMarkup:
    from database import get_user, is_subscription_active
    
    user = get_user(user_id)
    if not user:
        return InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_profile")]
        ])
    
    current_sub = user.get('subscription_type', 'free')
    active = is_subscription_active(user_id)
    buttons = []
    
    # Если это максимальная подписка (Eclipse)
    if current_sub == 'tier3':
        pass
    # Если это Nova
    elif current_sub == 'tier2':
        if active:
            buttons.append([InlineKeyboardButton(text="Zenith Eclipse - 700₽", callback_data="sub_tier3")])
        else:
            # Истекшая Nova - показываем улучшение
            buttons.append([InlineKeyboardButton(text="Zenith Nova - 500₽", callback_data="sub_tier2")])
            buttons.append([InlineKeyboardButton(text="Zenith Eclipse - 700₽", callback_data="sub_tier3")])
    # Если это Pulse
    elif current_sub == 'tier1':
        if active:
            buttons.append([InlineKeyboardButton(text="Zenith Nova - 500₽", callback_data="sub_tier2")])
            buttons.append([InlineKeyboardButton(text="Zenith Eclipse - 700₽", callback_data="sub_tier3")])
        else:
            # Истекший Pulse - показываем улучшения
            buttons.append([InlineKeyboardButton(text="Zenith Pulse - 300₽", callback_data="sub_tier1")])
            buttons.append([InlineKeyboardButton(text="Zenith Nova - 500₽", callback_data="sub_tier2")])
            buttons.append([InlineKeyboardButton(text="Zenith Eclipse - 700₽", callback_data="sub_tier3")])
    # Если бесплатная (Spark)
    else:
        buttons.append([InlineKeyboardButton(text="Zenith Pulse - 300₽", callback_data="sub_tier1")])
        buttons.append([InlineKeyboardButton(text="Zenith Nova - 500₽", callback_data="sub_tier2")])
        buttons.append([InlineKeyboardButton(text="Zenith Eclipse - 700₽", callback_data="sub_tier3")])
    
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_profile")])
    
    return InlineKeyboardMarkup(inline_keyboard=buttons)

async def show_subscriptions_menu(callback: CallbackQuery):
    try:
        keyboard = get_subscriptions_keyboard(callback.from_user.id)
        await callback.message.edit_text(
            text=get_subscription_menu_text(callback.from_user.id),
            reply_markup=keyboard
        )
        await callback.answer()
    except Exception as e:
        print(f"Ошибка в show_subscriptions_menu: {e}")
        await callback.answer()

async def handle_subscription_selection(callback: CallbackQuery):
    try:
        sub_type = callback.data.split("_")[1]
        user_id = callback.from_user.id
        user = get_user(user_id)

        if sub_type in PRICES:
            current_sub = user.get('subscription_type', 'free')
            
            # Проверяем, можно ли улучшить подписку
            can_upgrade = False
            if current_sub == 'free' and sub_type in ['tier1', 'tier2', 'tier3']:
                can_upgrade = True
            elif current_sub == 'tier1' and sub_type in ['tier2', 'tier3']:
                can_upgrade = True
            elif current_sub == 'tier2' and sub_type == 'tier3':
                can_upgrade = True
            elif current_sub == 'tier3':
                # Для tier3 можно только продлить
                can_upgrade = True
            
            if not can_upgrade:
                await callback.answer("Невозможно приобрести эту подписку", show_alert=True)
                return

            # Проверяем наличие скидки у пользователя
            from database import get_user_active_discount
            discount = get_user_active_discount(user_id)
            discount_percent = 0
            if discount:
                discount_percent = discount.get('discount_percent', 0)

            # Рассчитываем цену со скидкой
            original_price = PRICES[sub_type]
            discount_amount = int(original_price * discount_percent / 100)
            final_price = original_price - discount_amount
            
            # Проверяем баланс
            if user['balance'] < final_price:
                if discount:
                    await callback.answer(
                        f"❌ Недостаточно средств на балансе.\n"
                        f"Цена со скидкой: {final_price} руб. (скидка {discount_percent}%)\n"
                        f"Ваш баланс: {user['balance']} руб.", 
                        show_alert=True
                    )
                else:
                    await callback.answer("❌ Недостаточно средств на балансе.", show_alert=True)
                return

            # Списываем средства
            update_balance(user_id, -final_price)
            
            # Отмечаем скидку как использованную, если она была применена
            if discount:
                from database import mark_discount_as_used
                mark_discount_as_used(user_id, discount['discount_code'])

            # Обновляем подписку
            update_subscription(user_id, sub_type, DURATIONS[sub_type])

            # Обрабатываем реферальные комиссии
            from database import process_referral_commission
            process_referral_commission(user_id, sub_type, original_price)

            # Формируем сообщение о покупке
            price_info = f"💳 Списано {final_price} руб."
            if discount_percent > 0:
                price_info += f" (скидка {discount_percent}%: -{discount_amount} руб.)"
            
            await callback.message.edit_text(
                text=f"✅ Подписка активирована: {get_subscription_name(sub_type)}.\n"
                     f"{price_info}\n"
                     f"📅 Истекает: {(datetime.now() + timedelta(days=DURATIONS[sub_type])).strftime('%d.%m.%Y')}",
                reply_markup=get_profile_keyboard(user_id)
            )
            await callback.answer()
    except Exception as e:
        print(f"Ошибка в handle_subscription_selection: {e}")
        await callback.answer("Произошла ошибка при обработке подписки")

def get_subscription_name(sub_type: str) -> str:
    names = {
        'free': 'Zenith Spark',
        'tier1': 'Zenith Pulse',
        'tier2': 'Zenith Nova',
        'tier3': 'Zenith Eclipse'
    }
    return names.get(sub_type, 'Zenith Spark')

async def handle_back_to_profile(callback: CallbackQuery):
    bot = get_bot()
    try:
        await callback.answer()
        await callback.message.delete()
        await show_profile(callback, bot)
    except Exception as e:
        print(f"Ошибка в handle_back_to_profile: {e}")
        await callback.answer()