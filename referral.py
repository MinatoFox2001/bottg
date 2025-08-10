from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery, Message
from database import (
    get_user, 
    get_referral_link, 
    get_referral_stats, 
    get_referral_tree,
    get_total_referral_liability,
    get_detailed_referral_tree,
    get_referral_chain_info,
    get_referral_earnings_by_level
)
from shared import bot

def get_referral_keyboard(user_id: int) -> InlineKeyboardMarkup:
    """Создает клавиатуру для реферальной системы"""
    buttons = [
        [InlineKeyboardButton(text="📊 Моя статистика", callback_data="referral_stats")],
        [InlineKeyboardButton(text="👥 Мои рефералы", callback_data="referral_tree")],
        [InlineKeyboardButton(text="🔍 Детальная структура", callback_data="referral_detailed")],
        [InlineKeyboardButton(text="🔗 Моя ссылка", callback_data="referral_link")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_profile")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

async def show_referral_menu(callback: CallbackQuery):
    """Показывает главное меню реферальной системы"""
    try:
        user_id = callback.from_user.id
        user = get_user(user_id)
        
        if not user:
            await callback.answer("❌ Пользователь не найден")
            return
        
        # Получаем базовую статистику
        stats = get_referral_stats(user_id)
        
        menu_text = (
            "🎯 <b>Реферальная система</b>\n\n"
            "Приглашайте друзей и получайте комиссию с их покупок!\n\n"
            f"👥 Всего рефералов: {stats['total_referrals']}\n"
            f"💰 Общий доход: {stats['total_income']} руб.\n\n"
            "📊 <b>Комиссии по уровням:</b>\n"
            "• 1 уровень: 15% от покупки\n"
            "• 2 уровень: 10% от покупки\n"
            "• 3-10 уровень: по 5% от покупки\n\n"
            "🔄 <b>Многоуровневая система:</b>\n"
            "Ваши рефералы тоже могут приглашать друзей!\n"
            "Вы получаете комиссию со всех уровней ниже.\n\n"
            "Выберите действие:"
        )
        
        keyboard = get_referral_keyboard(user_id)
        
        await callback.message.edit_text(
            text=menu_text,
            reply_markup=keyboard,
            parse_mode="HTML"
        )
        await callback.answer()
        
    except Exception as e:
        print(f"Ошибка в show_referral_menu: {e}")
        await callback.answer("❌ Произошла ошибка")

async def show_referral_stats(callback: CallbackQuery):
    """Показывает детальную статистику рефералов"""
    try:
        user_id = callback.from_user.id
        stats = get_referral_stats(user_id)
        
        stats_text = (
            "📊 <b>Моя реферальная статистика</b>\n\n"
            f"👥 <b>Общее количество рефералов:</b> {stats['total_referrals']}\n"
            f"💰 <b>Общий доход:</b> {stats['total_income']} руб.\n\n"
            "📈 <b>Детализация по уровням:</b>\n"
        )
        
        # Добавляем информацию по каждому уровню
        for level in sorted(stats['level_counts'].keys()):
            count = stats['level_counts'][level]
            income = stats['level_income'].get(level, 0)
            stats_text += f"• {level} уровень: {count} чел. | {income} руб.\n"
        
        if not stats['level_counts']:
            stats_text += "• Пока нет рефералов\n"
        
        stats_text += "\n🔙 Нажмите кнопку «Назад» для возврата"
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Назад", callback_data="referral_menu")]
        ])
        
        await callback.message.edit_text(
            text=stats_text,
            reply_markup=keyboard,
            parse_mode="HTML"
        )
        await callback.answer()
        
    except Exception as e:
        print(f"Ошибка в show_referral_stats: {e}")
        await callback.answer("❌ Произошла ошибка")

async def show_referral_tree(callback: CallbackQuery):
    """Показывает дерево рефералов пользователя"""
    try:
        user_id = callback.from_user.id
        referrals = get_referral_tree(user_id)
        
        if not referrals:
            tree_text = (
                "👥 <b>Мои рефералы</b>\n\n"
                "У вас пока нет рефералов.\n\n"
                "Поделитесь своей реферальной ссылкой с друзьями!\n"
                "За каждого приглашенного друга вы получите комиссию с его покупок подписок."
            )
        else:
            tree_text = "👥 <b>Мои рефералы</b>\n\n"
            
            # Группируем рефералов по уровням
            levels = {}
            for ref in referrals:
                level = ref['level']
                if level not in levels:
                    levels[level] = []
                levels[level].append(ref)
            
            # Выводим по уровням
            for level in sorted(levels.keys()):
                tree_text += f"📊 <b>{level} уровень:</b>\n"
                for ref in levels[level]:
                    username = ref['username'] or "Без username"
                    full_name = ref['full_name'] or "Без имени"
                    tree_text += f"• @{username} ({full_name})\n"
                tree_text += "\n"
        
        tree_text += "🔙 Нажмите кнопку «Назад» для возврата"
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Назад", callback_data="referral_menu")]
        ])
        
        await callback.message.edit_text(
            text=tree_text,
            reply_markup=keyboard,
            parse_mode="HTML"
        )
        await callback.answer()
        
    except Exception as e:
        print(f"Ошибка в show_referral_tree: {e}")
        await callback.answer("❌ Произошла ошибка")

async def show_referral_link(callback: CallbackQuery):
    """Показывает реферальную ссылку пользователя"""
    try:
        user_id = callback.from_user.id
        referral_code = get_referral_link(user_id)
        
        if not referral_code:
            await callback.answer("❌ Ошибка получения реферальной ссылки")
            return
        
        # Формируем ссылку для Telegram
        bot_username = (await bot.get_me()).username
        referral_url = f"https://t.me/{bot_username}?start={referral_code}"
        
        link_text = (
            "🔗 <b>Моя реферальная ссылка</b>\n\n"
            f"<code>{referral_url}</code>\n\n"
            "📱 <b>Как использовать:</b>\n"
            "1. Скопируйте ссылку выше\n"
            "2. Отправьте друзьям\n"
            "3. Когда они зарегистрируются по вашей ссылке,\n"
            "   вы станете их реферером\n"
            "4. Получайте комиссию с их покупок!\n\n"
            "💰 <b>Ваши комиссии:</b>\n"
            "• 15% с покупок рефералов 1 уровня\n"
            "• 10% с покупок рефералов 2 уровня\n"
            "• 5% с покупок рефералов 3-10 уровня\n\n"
            "🔄 <b>Многоуровневая система:</b>\n"
            "Когда ваш реферал приглашает друга, вы получаете комиссию\n"
            "с покупок этого друга на уровень ниже.\n\n"
            "🔙 Нажмите кнопку «Назад» для возврата"
        )
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Назад", callback_data="referral_menu")]
        ])
        
        await callback.message.edit_text(
            text=link_text,
            reply_markup=keyboard,
            parse_mode="HTML"
        )
        await callback.answer()
        
    except Exception as e:
        print(f"Ошибка в show_referral_link: {e}")
        await callback.answer("❌ Произошла ошибка")

async def handle_referral_callback(callback: CallbackQuery):
    """Обработчик всех callback'ов реферальной системы"""
    try:
        if callback.data == "referral_menu":
            await show_referral_menu(callback)
        elif callback.data == "referral_stats":
            await show_referral_stats(callback)
        elif callback.data == "referral_tree":
            await show_referral_tree(callback)
        elif callback.data == "referral_link":
            await show_referral_link(callback)
        elif callback.data == "referral_detailed":
            await show_detailed_referral_info(callback)
        else:
            await callback.answer("❌ Неизвестное действие")
    except Exception as e:
        print(f"Ошибка в handle_referral_callback: {e}")
        await callback.answer("❌ Произошла ошибка")

async def show_detailed_referral_info(callback: CallbackQuery):
    """Показывает детальную информацию о реферальной структуре"""
    try:
        user_id = callback.from_user.id
        
        # Получаем детальную информацию
        detailed_tree = get_detailed_referral_tree(user_id)
        chain_info = get_referral_chain_info(user_id)
        earnings_by_level = get_referral_earnings_by_level(user_id)
        
        text = "🔍 <b>Детальная информация о реферальной структуре</b>\n\n"
        
        # Информация о том, кто пригласил пользователя
        if chain_info:
            text += "👤 <b>Кто вас пригласил:</b>\n"
            for ref in chain_info:
                username = ref['username'] or "Без username"
                level = ref['level']
                earned = ref['earned_from_me']
                text += f"• {level} уровень: @{username} | Заработал с вас: {earned} руб.\n"
            text += "\n"
        else:
            text += "👤 <b>Кто вас пригласил:</b>\n"
            text += "• Вы зарегистрировались самостоятельно\n\n"
        
        # Детальная информация о рефералах
        if detailed_tree:
            text += "👥 <b>Ваши рефералы:</b>\n\n"
            
            # Группируем по уровням
            levels = {}
            for ref in detailed_tree:
                level = ref['level']
                if level not in levels:
                    levels[level] = []
                levels[level].append(ref)
            
            # Выводим по уровням
            for level in sorted(levels.keys()):
                text += f"📊 <b>{level} уровень:</b>\n"
                for ref in levels[level]:
                    username = ref['username'] or "Без username"
                    full_name = ref['full_name'] or "Без имени"
                    sub_type = ref['subscription_type']
                    earned = ref['total_earned']
                    
                    # Определяем статус подписки
                    if sub_type == 'free':
                        status = "🆓 Бесплатный"
                    else:
                        status = f"💎 {sub_type}"
                    
                    text += f"• @{username} ({full_name}) | {status} | Заработали: {earned} руб.\n"
                text += "\n"
        else:
            text += "👥 <b>Ваши рефералы:</b>\n"
            text += "• Пока нет рефералов\n\n"
        
        # Статистика по уровням
        if earnings_by_level:
            text += "📈 <b>Доходы по уровням:</b>\n"
            for level in sorted(earnings_by_level.keys()):
                level_info = earnings_by_level[level]
                text += f"• {level} уровень: {level_info['referrals_count']} чел. | "
                text += f"Доход: {level_info['total_earnings']} руб.\n"
        
        text += "\n🔙 Нажмите кнопку «Назад» для возврата"
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Назад", callback_data="referral_menu")]
        ])
        
        await callback.message.edit_text(
            text=text,
            reply_markup=keyboard,
            parse_mode="HTML"
        )
        await callback.answer()
        
    except Exception as e:
        print(f"Ошибка в show_detailed_referral_info: {e}")
        await callback.answer("❌ Произошла ошибка")
