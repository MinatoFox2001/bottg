#!/usr/bin/env python3
"""
Тестовый скрипт для проверки реферальной системы
"""

import sqlite3
from database import (
    init_db, 
    create_user, 
    get_user, 
    get_referral_link, 
    get_referral_stats,
    get_referral_tree,
    update_subscription,
    get_total_referral_liability
)

def test_referral_system():
    """Тестирует реферальную систему"""
    print("🧪 Тестирование реферальной системы...")
    
    # Инициализируем базу данных
    init_db()
    print("✅ База данных инициализирована")
    
    # Создаем тестовых пользователей
    print("\n👥 Создаем тестовых пользователей...")
    
    # Создаем первого пользователя (без реферера)
    create_user(1001, "test_user1", "Тестовый Пользователь 1")
    print("✅ Создан пользователь 1001")
    
    # Создаем второго пользователя с реферером
    create_user(1002, "test_user2", "Тестовый Пользователь 2", "test_code_1001")
    print("✅ Создан пользователь 1002 с реферером")
    
    # Создаем третьего пользователя с реферером
    create_user(1003, "test_user3", "Тестовый Пользователь 3", "test_code_1002")
    print("✅ Создан пользователь 1003 с реферером")
    
    # Проверяем реферальные ссылки
    print("\n🔗 Проверяем реферальные ссылки...")
    
    link1 = get_referral_link(1001)
    link2 = get_referral_link(1002)
    link3 = get_referral_link(1003)
    
    print(f"Пользователь 1001: {link1}")
    print(f"Пользователь 1002: {link2}")
    print(f"Пользователь 1003: {link3}")
    
    # Проверяем статистику рефералов
    print("\n📊 Проверяем статистику рефералов...")
    
    stats1 = get_referral_stats(1001)
    stats2 = get_referral_stats(1002)
    stats3 = get_referral_stats(1003)
    
    print(f"Пользователь 1001: {stats1}")
    print(f"Пользователь 1002: {stats2}")
    print(f"Пользователь 1003: {stats3}")
    
    # Проверяем дерево рефералов
    print("\n🌳 Проверяем дерево рефералов...")
    
    tree1 = get_referral_tree(1001)
    tree2 = get_referral_tree(1002)
    tree3 = get_referral_tree(1003)
    
    print(f"Дерево пользователя 1001: {tree1}")
    print(f"Дерево пользователя 1002: {tree2}")
    print(f"Дерево пользователя 1003: {tree3}")
    
    # Тестируем покупку подписки и начисление комиссий
    print("\n💰 Тестируем покупку подписки...")
    
    # Покупаем подписку пользователю 1003
    update_subscription(1003, "tier1", 30)
    print("✅ Пользователь 1003 купил подписку tier1")
    
    # Проверяем статистику после покупки
    print("\n📊 Статистика после покупки подписки...")
    
    stats1_after = get_referral_stats(1001)
    stats2_after = get_referral_stats(1002)
    
    print(f"Пользователь 1001 после покупки: {stats1_after}")
    print(f"Пользователь 1002 после покупки: {stats2_after}")
    
    # Проверяем общие обязательства
    print("\n⚠️ Проверяем общие обязательства...")
    
    total_liability = get_total_referral_liability()
    print(f"Общие обязательства по реферальным выплатам: {total_liability} руб.")
    
    print("\n🎉 Тестирование завершено!")

if __name__ == "__main__":
    test_referral_system()
