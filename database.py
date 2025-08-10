import sqlite3
from typing import Dict, Optional, List
from datetime import datetime, timedelta
from config import ROOT_ADMIN_ID

DATABASE_NAME = "users.db"

def dict_factory(cursor, row):
    return {col[0]: row[idx] for idx, col in enumerate(cursor.description)}

def init_db():
    with sqlite3.connect(DATABASE_NAME) as conn:
        conn.row_factory = dict_factory
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                full_name TEXT,
                balance INTEGER DEFAULT 0,
                mode TEXT DEFAULT 'chat',
                subscription_type TEXT DEFAULT 'free',
                subscription_expires DATETIME,
                tokens_used_today INTEGER DEFAULT 0,
                last_token_reset DATE DEFAULT CURRENT_DATE
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS message_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                role TEXT,
                message TEXT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        # Таблица для администраторов
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS admins (
                user_id INTEGER PRIMARY KEY,
                added_by INTEGER,
                added_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()
    
    # Инициализируем таблицы скидок и рефералов
    init_discounts_table()
    init_user_discounts_table()
    init_referral_tables()

def log_message(user_id: int, role: str, message: str):
    with sqlite3.connect(DATABASE_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO message_logs (user_id, role, message)
            VALUES (?, ?, ?)
        """, (user_id, role, message))
        conn.commit()

def get_last_messages(user_id: int, limit: int = 10) -> List[Dict]:
    with sqlite3.connect(DATABASE_NAME) as conn:
        conn.row_factory = dict_factory
        cursor = conn.cursor()
        cursor.execute("""
            SELECT role, message FROM message_logs
            WHERE user_id = ? ORDER BY timestamp DESC LIMIT ?
        """, (user_id, limit))
        return list(reversed(cursor.fetchall()))

def get_user(user_id: int) -> Optional[Dict]:
    with sqlite3.connect(DATABASE_NAME) as conn:
        conn.row_factory = dict_factory
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        return cursor.fetchone()

def create_user(user_id: int, username: str, full_name: str, referrer_code: str = None):
    with sqlite3.connect(DATABASE_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("""INSERT OR IGNORE INTO users (
            user_id, username, full_name, subscription_type
        ) VALUES (?, ?, ?, ?)""", (user_id, username, full_name, 'free'))
        
        # Создаем реферальную ссылку для пользователя
        create_referral_link(user_id)
        
        # Если есть реферальный код, добавляем пользователя в реферальную систему
        if referrer_code:
            referrer_id = get_user_by_referral_code(referrer_code)
            if referrer_id and referrer_id != user_id:
                add_referral(referrer_id, user_id)
        
        conn.commit()


def update_balance(user_id: int, amount: int):
    with sqlite3.connect(DATABASE_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE users SET balance = balance + ? WHERE user_id = ?",
            (amount, user_id)
        )
        conn.commit()

def update_user_mode(user_id: int, mode: str):
    with sqlite3.connect(DATABASE_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE users SET mode = ? WHERE user_id = ?",
            (mode, user_id)
        )
        conn.commit()

def update_subscription(user_id: int, sub_type: str, duration_days: int):
    expires = datetime.now() + timedelta(days=duration_days)
    
    # Получаем цену подписки для расчета комиссий
    prices = {'tier1': 300, 'tier2': 500, 'tier3': 700}
    subscription_price = prices.get(sub_type, 0)
    
    with sqlite3.connect(DATABASE_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE users SET subscription_type = ?, subscription_expires = ? WHERE user_id = ?",
            (sub_type, expires.isoformat(), user_id)
        )
        conn.commit()
    
    # Обрабатываем реферальные комиссии
    if subscription_price > 0:
        process_referral_commission(user_id, sub_type, subscription_price)

def get_subscription_info(user_id: int) -> dict:
    with sqlite3.connect(DATABASE_NAME) as conn:
        conn.row_factory = dict_factory
        cursor = conn.cursor()
        cursor.execute("""
            SELECT subscription_type, subscription_expires, 
                   tokens_used_today, last_token_reset
            FROM users WHERE user_id = ?
        """, (user_id,))
        return cursor.fetchone()

def reset_daily_tokens_if_needed(user_id: int):
    today = datetime.now().date()
    with sqlite3.connect(DATABASE_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE users 
            SET tokens_used_today = 0, last_token_reset = ?
            WHERE user_id = ? AND last_token_reset < ?
        """, (today.isoformat(), user_id, today.isoformat()))
        conn.commit()

def increment_token_usage(user_id: int, tokens_used: int):
    with sqlite3.connect(DATABASE_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE users 
            SET tokens_used_today = tokens_used_today + ?
            WHERE user_id = ?
        """, (tokens_used, user_id))
        conn.commit()

def get_active_subscription(user_id: int) -> dict:
    """Возвращает активную подписку пользователя"""
    # Если user_id не определен, 0 или None - возвращаем None
    if not user_id:
        return None
        
    try:
        with sqlite3.connect(DATABASE_NAME) as conn:
            conn.row_factory = dict_factory
            cursor = conn.cursor()
            cursor.execute("SELECT subscription_type, subscription_expires FROM users WHERE user_id = ?", (user_id,))
            result = cursor.fetchone()
            return {
                'type': result[0] if result else 'free',
                'expires': result[1] if result else None
            } if result else None
    except Exception:
        return None

def is_subscription_active(user_id: int) -> bool:
    """Проверяет, активна ли подписка"""
    # Если user_id не определен, 0 или None - сразу возвращаем False без ошибок
    if not user_id:
        return False
        
    try:
        subscription = get_active_subscription(user_id)
        if not subscription or not subscription.get('type') or subscription['type'] == 'free':
            return False
        
        expires = subscription.get('expires')
        if not expires:
            return False
            
        # Обработка строки даты
        if isinstance(expires, str):
            # Удаляем информацию о часовом поясе если есть
            expires = expires.split('+')[0]
            expires_dt = datetime.fromisoformat(expires)
            
        return expires_dt > datetime.now()
    except Exception:
        return False
def is_user_admin(user_id: int) -> bool:
    
    # Root админ всегда имеет доступ
    if user_id == ROOT_ADMIN_ID:
        return True
    
    try:
        with sqlite3.connect(DATABASE_NAME) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT 1 FROM admins WHERE user_id = ?", (user_id,))
            return cursor.fetchone() is not None
    except Exception:
        return False

def add_admin(user_id: int, added_by: int) -> bool:
    """Добавляет администратора"""
    try:
        with sqlite3.connect(DATABASE_NAME) as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT OR IGNORE INTO admins (user_id, added_by) VALUES (?, ?)",
                (user_id, added_by)
            )
            conn.commit()
            return True
    except Exception:
        return False

def remove_admin(user_id: int) -> bool:
    """Удаляет администратора"""
    try:
        with sqlite3.connect(DATABASE_NAME) as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM admins WHERE user_id = ?", (user_id,))
            conn.commit()
            return True
    except Exception:
        return False

def get_all_admins() -> List[Dict]:
    """Возвращает список всех администраторов"""
    try:
        with sqlite3.connect(DATABASE_NAME) as conn:
            conn.row_factory = dict_factory
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM admins")
            return cursor.fetchall()
    except Exception:
        return []
    
def get_user_info(user_id: int) -> Optional[Dict]:
    """Получает информацию о пользователе по ID"""
    with sqlite3.connect(DATABASE_NAME) as conn:
        conn.row_factory = dict_factory
        cursor = conn.cursor()
        cursor.execute("SELECT user_id, username, full_name, balance, subscription_type FROM users WHERE user_id = ?", (user_id,))
        return cursor.fetchone()
    
# Добавьте эти функции в конец файла database.py:

def init_discounts_table():
    """Создает таблицу для скидочных кодов"""
    with sqlite3.connect(DATABASE_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS discount_codes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT UNIQUE NOT NULL,
                discount_percent INTEGER NOT NULL,
                max_uses INTEGER NOT NULL,
                used_count INTEGER DEFAULT 0,
                created_by INTEGER NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                is_active BOOLEAN DEFAULT 1
            )
        """)
        conn.commit()

def init_user_discounts_table():
    """Создает таблицу для хранения примененных скидок пользователей"""
    with sqlite3.connect(DATABASE_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS user_discounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                discount_code TEXT NOT NULL,
                applied_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                used BOOLEAN DEFAULT 0,
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            )
        """)
        conn.commit()

def apply_discount_to_user(user_id: int, code: str) -> bool:
    """Применяет скидку к пользователю (сохраняет для последующего использования)"""
    try:
        with sqlite3.connect(DATABASE_NAME) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO user_discounts (user_id, discount_code, used)
                VALUES (?, ?, 0)
            """, (user_id, code))
            conn.commit()
            return True
    except Exception as e:
        print(f"Ошибка при применении скидки к пользователю: {e}")
        return False

def get_user_active_discount(user_id: int) -> Optional[Dict]:
    """Получает активную (неиспользованную) скидку пользователя"""
    with sqlite3.connect(DATABASE_NAME) as conn:
        conn.row_factory = dict_factory
        cursor = conn.cursor()
        cursor.execute("""
            SELECT ud.*, dc.discount_percent 
            FROM user_discounts ud
            JOIN discount_codes dc ON ud.discount_code = dc.code
            WHERE ud.user_id = ? AND ud.used = 0 AND dc.is_active = 1
        """, (user_id,))
        return cursor.fetchone()

def mark_discount_as_used(user_id: int, code: str) -> bool:
    """Отмечает скидку как использованную"""
    try:
        with sqlite3.connect(DATABASE_NAME) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE user_discounts 
                SET used = 1 
                WHERE user_id = ? AND discount_code = ?
            """, (user_id, code))
            conn.commit()
            return cursor.rowcount > 0
    except Exception as e:
        print(f"Ошибка при отметке скидки как использованной: {e}")
        return False

def create_discount_code(code: str, discount_percent: int, max_uses: int, created_by: int) -> bool:
    """Создает новый скидочный код"""
    try:
        with sqlite3.connect(DATABASE_NAME) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO discount_codes (code, discount_percent, max_uses, created_by)
                VALUES (?, ?, ?, ?)
            """, (code, discount_percent, max_uses, created_by))
            conn.commit()
            return True
    except Exception as e:
        print(f"Ошибка при создании скидочного кода: {e}")
        return False

def get_discount_code(code: str) -> Optional[Dict]:
    """Получает информацию о скидочном коде"""
    with sqlite3.connect(DATABASE_NAME) as conn:
        conn.row_factory = dict_factory
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM discount_codes WHERE code = ? AND is_active = 1
        """, (code,))
        return cursor.fetchone()

def use_discount_code(code: str) -> bool:
    """Увеличивает счетчик использований скидочного кода"""
    try:
        with sqlite3.connect(DATABASE_NAME) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE discount_codes 
                SET used_count = used_count + 1 
                WHERE code = ? AND is_active = 1 AND used_count < max_uses
            """, (code,))
            conn.commit()
            return cursor.rowcount > 0
    except Exception as e:
        print(f"Ошибка при использовании скидочного кода: {e}")
        return False

def get_all_discount_codes() -> List[Dict]:
    """Получает все скидочные коды"""
    with sqlite3.connect(DATABASE_NAME) as conn:
        conn.row_factory = dict_factory
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM discount_codes ORDER BY created_at DESC
        """)
        return cursor.fetchall()

def delete_discount_code(code: str) -> bool:
    """Удаляет скидочный код"""
    try:
        with sqlite3.connect(DATABASE_NAME) as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM discount_codes WHERE code = ?", (code,))
            conn.commit()
            return cursor.rowcount > 0
    except Exception as e:
        print(f"Ошибка при удалении скидочного кода: {e}")
        return False

def deactivate_discount_code(code: str) -> bool:
    """Деактивирует скидочный код"""
    try:
        with sqlite3.connect(DATABASE_NAME) as conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE discount_codes SET is_active = 0 WHERE code = ?", (code,))
            conn.commit()
            return cursor.rowcount > 0
    except Exception as e:
        print(f"Ошибка при деактивации скидочного кода: {e}")
        return False

def init_referral_tables():
    """Создает таблицы для реферальной системы"""
    with sqlite3.connect(DATABASE_NAME) as conn:
        cursor = conn.cursor()
        
        # Таблица рефералов
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS referrals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                referrer_id INTEGER NOT NULL,
                referred_id INTEGER NOT NULL UNIQUE,
                level INTEGER NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (referrer_id) REFERENCES users (user_id),
                FOREIGN KEY (referred_id) REFERENCES users (user_id)
            )
        """)
        
        # Таблица реферальных выплат
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS referral_payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                from_user_id INTEGER NOT NULL,
                to_user_id INTEGER NOT NULL,
                subscription_type TEXT NOT NULL,
                subscription_price INTEGER NOT NULL,
                commission_amount INTEGER NOT NULL,
                level INTEGER NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (from_user_id) REFERENCES users (user_id),
                FOREIGN KEY (to_user_id) REFERENCES users (user_id)
            )
        """)
        
        # Таблица реферальных ссылок
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS referral_links (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL UNIQUE,
                referral_code TEXT UNIQUE NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            )
        """)
        
        conn.commit()

def generate_referral_code(user_id: int) -> str:
    """Генерирует уникальный реферальный код для пользователя"""
    import hashlib
    import random
    import string
    
    # Создаем базовый код из user_id
    base = hashlib.md5(str(user_id).encode()).hexdigest()[:8]
    # Добавляем случайные символы
    random_chars = ''.join(random.choices(string.ascii_uppercase + string.digits, k=4))
    return f"{base}{random_chars}"

def create_referral_link(user_id: int) -> str:
    """Создает реферальную ссылку для пользователя"""
    with sqlite3.connect(DATABASE_NAME) as conn:
        cursor = conn.cursor()
        
        # Проверяем, есть ли уже ссылка
        cursor.execute("SELECT referral_code FROM referral_links WHERE user_id = ?", (user_id,))
        existing = cursor.fetchone()
        
        if existing:
            return existing['referral_code']
        
        # Создаем новую ссылку
        referral_code = generate_referral_code(user_id)
        cursor.execute(
            "INSERT INTO referral_links (user_id, referral_code) VALUES (?, ?)",
            (user_id, referral_code)
        )
        conn.commit()
        return referral_code

def get_referral_link(user_id: int) -> Optional[str]:
    """Получает реферальную ссылку пользователя"""
    with sqlite3.connect(DATABASE_NAME) as conn:
        conn.row_factory = dict_factory
        cursor = conn.cursor()
        cursor.execute("SELECT referral_code FROM referral_links WHERE user_id = ?", (user_id,))
        result = cursor.fetchone()
        return result['referral_code'] if result else None

def get_user_by_referral_code(referral_code: str) -> Optional[int]:
    """Получает user_id по реферальному коду"""
    with sqlite3.connect(DATABASE_NAME) as conn:
        conn.row_factory = dict_factory
        cursor = conn.cursor()
        cursor.execute("SELECT user_id FROM referral_links WHERE referral_code = ?", (referral_code,))
        result = cursor.fetchone()
        return result['user_id'] if result else None

def add_referral(referrer_id: int, referred_id: int):
    """Добавляет реферала в систему с многоуровневой структурой"""
    with sqlite3.connect(DATABASE_NAME) as conn:
        cursor = conn.cursor()
        
        # Получаем полную цепочку рефералов для referrer_id
        cursor.execute("""
            WITH RECURSIVE referral_chain AS (
                -- Базовый случай: пользователь без реферера
                SELECT user_id, 0 as level
                FROM users 
                WHERE user_id = ? AND user_id NOT IN (SELECT referred_id FROM referrals)
                
                UNION ALL
                
                -- Рекурсивный случай: получаем реферера текущего пользователя
                SELECT r.referrer_id, rc.level + 1
                FROM referrals r
                JOIN referral_chain rc ON r.referred_id = rc.user_id
                WHERE rc.level < 10  -- Ограничиваем глубину до 10 уровней
            )
            SELECT user_id, level FROM referral_chain
            ORDER BY level
        """, (referrer_id,))
        
        referral_chain = cursor.fetchall()
        
        # Если referrer_id не имеет реферера, то новый пользователь будет на 1-м уровне
        if not referral_chain:
            new_level = 1
        else:
            # Находим максимальный уровень в цепочке и добавляем 1
            max_level = max(row['level'] for row in referral_chain)
            new_level = max_level + 1
        
        # Добавляем реферала
        cursor.execute("""
            INSERT INTO referrals (referrer_id, referred_id, level) 
            VALUES (?, ?, ?)
        """, (referrer_id, referred_id, new_level))
        
        # Теперь нужно добавить связи для всех уровней выше
        # Создаем временную таблицу для хранения всех связей
        cursor.execute("""
            CREATE TEMPORARY TABLE IF NOT EXISTS temp_referrals (
                referrer_id INTEGER,
                referred_id INTEGER,
                level INTEGER
            )
        """)
        
        # Очищаем временную таблицу
        cursor.execute("DELETE FROM temp_referrals")
        
        # Добавляем прямую связь
        cursor.execute("""
            INSERT INTO temp_referrals (referrer_id, referred_id, level)
            VALUES (?, ?, ?)
        """, (referrer_id, referred_id, new_level))
        
        # Добавляем связи для всех уровней выше
        for chain_item in referral_chain:
            chain_user_id = chain_item['user_id']
            chain_level = chain_item['level']
            
            # Пропускаем корневого пользователя (уровень 0)
            if chain_level > 0:
                # Добавляем связь между chain_user_id и referred_id
                cursor.execute("""
                    INSERT INTO temp_referrals (referrer_id, referred_id, level)
                    VALUES (?, ?, ?)
                """, (chain_user_id, referred_id, chain_level + 1))
        
        # Теперь обновляем основную таблицу referrals
        # Сначала удаляем существующие записи для этого пользователя
        cursor.execute("DELETE FROM referrals WHERE referred_id = ?", (referred_id,))
        
        # Добавляем все новые связи
        cursor.execute("""
            INSERT INTO referrals (referrer_id, referred_id, level)
            SELECT referrer_id, referred_id, level FROM temp_referrals
        """)
        
        # Удаляем временную таблицу
        cursor.execute("DROP TABLE temp_referrals")
        
        conn.commit()

def get_referral_tree(user_id: int) -> List[Dict]:
    """Получает полное дерево рефералов пользователя"""
    with sqlite3.connect(DATABASE_NAME) as conn:
        conn.row_factory = dict_factory
        cursor = conn.cursor()
        
        # Получаем всех рефералов пользователя
        cursor.execute("""
            SELECT r.referred_id, r.level, u.username, u.full_name
            FROM referrals r
            JOIN users u ON r.referred_id = u.user_id
            WHERE r.referrer_id = ?
            ORDER BY r.level, r.created_at
        """, (user_id,))
        
        return cursor.fetchall()

def get_referral_stats(user_id: int) -> Dict:
    """Получает статистику рефералов пользователя"""
    with sqlite3.connect(DATABASE_NAME) as conn:
        conn.row_factory = dict_factory
        cursor = conn.cursor()
        
        # Общее количество рефералов
        cursor.execute("""
            SELECT COUNT(*) as total_referrals FROM referrals WHERE referrer_id = ?
        """, (user_id,))
        total_referrals = cursor.fetchone()['total_referrals']
        
        # Количество рефералов по уровням
        cursor.execute("""
            SELECT level, COUNT(*) as count FROM referrals 
            WHERE referrer_id = ? GROUP BY level
        """, (user_id,))
        level_counts = {row['level']: row['count'] for row in cursor.fetchall()}
        
        # Общий доход от рефералов
        cursor.execute("""
            SELECT SUM(commission_amount) as total_income FROM referral_payments 
            WHERE to_user_id = ?
        """, (user_id,))
        total_income = cursor.fetchone()['total_income'] or 0
        
        # Доход по уровням
        cursor.execute("""
            SELECT level, SUM(commission_amount) as income FROM referral_payments 
            WHERE to_user_id = ? GROUP BY level
        """, (user_id,))
        level_income = {row['level']: row['income'] for row in cursor.fetchall()}
        
        return {
            'total_referrals': total_referrals,
            'level_counts': level_counts,
            'total_income': total_income,
            'level_income': level_income
        }

def process_referral_commission(from_user_id: int, subscription_type: str, subscription_price: int):
    """Обрабатывает реферальные комиссии при покупке подписки с многоуровневой системой"""
    with sqlite3.connect(DATABASE_NAME) as conn:
        cursor = conn.cursor()
        
        # Получаем реферальную цепочку (всех рефереров пользователя)
        cursor.execute("""
            SELECT referrer_id, level FROM referrals 
            WHERE referred_id = ? ORDER BY level
        """, (from_user_id,))
        
        referrals = cursor.fetchall()
        
        # Процент комиссии для каждого уровня согласно вашей схеме
        commission_rates = {
            1: 15,  # Первый уровень - 15%
            2: 10,  # Второй уровень - 10%
            3: 5,   # Третий уровень - 5%
            4: 5,   # Четвертый уровень - 5%
            5: 5,   # Пятый уровень - 5%
            6: 5,   # Шестой уровень - 5%
            7: 5,   # Седьмой уровень - 5%
            8: 5,   # Восьмой уровень - 5%
            9: 5,   # Девятый уровень - 5%
            10: 5   # Десятый уровень - 5%
        }
        
        for referral in referrals:
            level = referral['level']
            referrer_id = referral['referrer_id']
            
            # Получаем процент комиссии для данного уровня
            commission_rate = commission_rates.get(level, 0)  # Если уровень больше 10, комиссия 0
            
            if commission_rate > 0:
                commission_amount = int(subscription_price * commission_rate / 100)
                
                if commission_amount > 0:
                    # Добавляем комиссию на баланс реферера
                    update_balance(referrer_id, commission_amount)
                    
                    # Записываем выплату
                    cursor.execute("""
                        INSERT INTO referral_payments 
                        (from_user_id, to_user_id, subscription_type, subscription_price, commission_amount, level)
                        VALUES (?, ?, ?, ?, ?, ?)
                    """, (from_user_id, referrer_id, subscription_type, subscription_price, commission_amount, level))
                    
                    print(f"Реферальная комиссия: {referrer_id} получает {commission_amount} руб. (уровень {level}, {commission_rate}%)")
        
        conn.commit()

def get_total_referral_liability() -> int:
    """Получает общую сумму обязательств по реферальным выплатам"""
    with sqlite3.connect(DATABASE_NAME) as conn:
        conn.row_factory = dict_factory
        cursor = conn.cursor()
        
        # Считаем все активные подписки и потенциальные выплаты
        cursor.execute("""
            SELECT u.subscription_type, u.subscription_expires
            FROM users u
            WHERE u.subscription_type != 'free' AND u.subscription_expires > datetime('now')
        """)
        
        active_subscriptions = cursor.fetchall()
        
        total_liability = 0
        
        for sub in active_subscriptions:
            sub_type = sub['subscription_type']
            # Получаем цену подписки
            prices = {'tier1': 300, 'tier2': 500, 'tier3': 700}
            price = prices.get(sub_type, 0)
            
            if price > 0:
                # Максимальная комиссия по новой схеме:
                # Уровень 1: 15%, Уровень 2: 10%, Уровни 3-10: по 5%
                # Итого: 15% + 10% + (8 * 5%) = 15% + 10% + 40% = 65%
                max_commission = int(price * 0.65)
                total_liability += max_commission
        
        return total_liability

def get_user_id_by_username(username: str) -> Optional[int]:
    """Получает ID пользователя по username"""
    with sqlite3.connect(DATABASE_NAME) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT user_id FROM users WHERE username = ? COLLATE NOCASE", (username,))
        result = cursor.fetchone()
        return result[0] if result else None

def get_detailed_referral_tree(user_id: int) -> List[Dict]:
    """Получает детальное дерево рефералов пользователя с информацией о доходах"""
    with sqlite3.connect(DATABASE_NAME) as conn:
        conn.row_factory = dict_factory
        cursor = conn.cursor()
        
        # Получаем всех рефералов пользователя с детальной информацией
        cursor.execute("""
            SELECT 
                r.referred_id,
                r.level,
                u.username,
                u.full_name,
                u.subscription_type,
                u.subscription_expires,
                COALESCE(SUM(rp.commission_amount), 0) as total_earned
            FROM referrals r
            JOIN users u ON r.referred_id = u.user_id
            LEFT JOIN referral_payments rp ON r.referred_id = rp.from_user_id AND rp.to_user_id = ?
            WHERE r.referrer_id = ?
            GROUP BY r.referred_id, r.level, u.username, u.full_name, u.subscription_type, u.subscription_expires
            ORDER BY r.level, r.created_at
        """, (user_id, user_id))
        
        return cursor.fetchall()

def get_referral_chain_info(user_id: int) -> List[Dict]:
    """Получает информацию о реферальной цепочке пользователя (кто его пригласил)"""
    with sqlite3.connect(DATABASE_NAME) as conn:
        conn.row_factory = dict_factory
        cursor = conn.cursor()
        
        # Получаем всех рефереров пользователя (кто его пригласил)
        cursor.execute("""
            SELECT 
                r.referrer_id,
                r.level,
                u.username,
                u.full_name,
                COALESCE(SUM(rp.commission_amount), 0) as earned_from_me
            FROM referrals r
            JOIN users u ON r.referrer_id = u.user_id
            LEFT JOIN referral_payments rp ON r.from_user_id = ? AND rp.to_user_id = r.referrer_id
            GROUP BY r.referrer_id, r.level, u.username, u.full_name
            ORDER BY r.level
        """, (user_id,))
        
        return cursor.fetchall()

def get_referral_earnings_by_level(user_id: int) -> Dict:
    """Получает доходы от рефералов по уровням"""
    with sqlite3.connect(DATABASE_NAME) as conn:
        conn.row_factory = dict_factory
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT 
                level,
                COUNT(DISTINCT r.referred_id) as referrals_count,
                SUM(rp.commission_amount) as total_earnings,
                AVG(rp.commission_amount) as avg_earnings
            FROM referrals r
            LEFT JOIN referral_payments rp ON r.referred_id = rp.from_user_id AND rp.to_user_id = ?
            WHERE r.referrer_id = ?
            GROUP BY level
            ORDER BY level
        """, (user_id, user_id))
        
        results = cursor.fetchall()
        earnings_by_level = {}
        
        for row in results:
            level = row['level']
            earnings_by_level[level] = {
                'referrals_count': row['referrals_count'],
                'total_earnings': row['total_earnings'] or 0,
                'avg_earnings': row['avg_earnings'] or 0
            }
        
        return earnings_by_level 
    