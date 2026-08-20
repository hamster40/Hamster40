import asyncio
import logging
import random
import sqlite3
from datetime import datetime, timedelta
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

# Настройка логирования
logging.basicConfig(level=logging.INFO)

# --- КОНФИГУРАЦИЯ ---
BOT_TOKEN = '8923556162:AAEMkkVrAoFcqBlzSnHfKHy40nQMIy64KEI'  # ЗАМЕНИТЕ НА СВОЙ ТОКЕН

# Инициализация бота и диспетчера
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# --- РАБОТА С БАЗОЙ ДАННЫХ SQLite ---
def init_db():
    conn = sqlite3.connect('casino_bot.db')
    cur = conn.cursor()
    cur.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            balance INTEGER DEFAULT 1000,
            last_bonus TEXT DEFAULT NULL
        )
    ''')
    conn.commit()
    conn.close()

def get_user(user_id):
    conn = sqlite3.connect('casino_bot.db')
    cur = conn.cursor()
    cur.execute("SELECT balance, last_bonus FROM users WHERE user_id = ?", (user_id,))
    result = cur.fetchone()
    if result is None:
        cur.execute("INSERT INTO users (user_id, balance) VALUES (?, ?)", (user_id, 1000))
        conn.commit()
        cur.execute("SELECT balance, last_bonus FROM users WHERE user_id = ?", (user_id,))
        result = cur.fetchone()
    conn.close()
    return result

def update_balance(user_id, amount):
    conn = sqlite3.connect('casino_bot.db')
    cur = conn.cursor()
    cur.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id))
    conn.commit()
    conn.close()

def set_bonus_time(user_id, time_str):
    conn = sqlite3.connect('casino_bot.db')
    cur = conn.cursor()
    cur.execute("UPDATE users SET last_bonus = ? WHERE user_id = ?", (time_str, user_id))
    conn.commit()
    conn.close()

# --- КЛАВИАТУРЫ ---
def main_menu():
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="🎰 Колесо", callback_data="game_wheel"),
        InlineKeyboardButton(text="🎲 Кости", callback_data="game_dice")
    )
    builder.row(
        InlineKeyboardButton(text="💰 Баланс", callback_data="balance"),
        InlineKeyboardButton(text="🎁 Бонус", callback_data="bonus")
    )
    return builder.as_markup()

def bet_keyboard(game_type):
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="10", callback_data=f"bet_{game_type}_10"),
        InlineKeyboardButton(text="50", callback_data=f"bet_{game_type}_50"),
        InlineKeyboardButton(text="100", callback_data=f"bet_{game_type}_100")
    )
    builder.row(
        InlineKeyboardButton(text="500", callback_data=f"bet_{game_type}_500"),
        InlineKeyboardButton(text="1000", callback_data=f"bet_{game_type}_1000")
    )
    builder.row(
        InlineKeyboardButton(text="🔙 Назад", callback_data="back")
    )
    return builder.as_markup()

# --- СОСТОЯНИЯ FSM (для игры в кости) ---
class DiceState(StatesGroup):
    waiting_choice = State()

# --- ОБРАБОТЧИК КОМАНДЫ /start ---
@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    user_id = message.from_user.id
    get_user(user_id)  # Регистрация, если нет
    await message.answer(
        f"👋 Привет, {message.from_user.first_name}!\n"
        f"Добро пожаловать в виртуальное казино.\n"
        f"Твой баланс: 1000 💰\n\n"
        f"Выбери игру:",
        reply_markup=main_menu()
    )

# --- ОБРАБОТЧИК КОМАНДЫ /balance (альтернатива кнопке) ---
@dp.message(Command("balance"))
async def cmd_balance(message: types.Message):
    user_id = message.from_user.id
    balance, _ = get_user(user_id)
    await message.answer(f"💰 Твой баланс: {balance} монет.")

# --- КОЛБЭКИ ГЛАВНОГО МЕНЮ ---
@dp.callback_query(lambda c: c.data == "back")
async def back_to_menu(callback: types.CallbackQuery):
    await callback.message.edit_text(
        "🏠 Главное меню. Выбери игру:",
        reply_markup=main_menu()
    )
    await callback.answer()

@dp.callback_query(lambda c: c.data == "balance")
async def show_balance(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    balance, _ = get_user(user_id)
    await callback.message.edit_text(
        f"💰 Твой текущий баланс: {balance} монет.",
        reply_markup=main_menu()
    )
    await callback.answer()

@dp.callback_query(lambda c: c.data == "bonus")
async def daily_bonus(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    balance, last_bonus = get_user(user_id)
    
    # Проверка времени
    if last_bonus:
        last_time = datetime.fromisoformat(last_bonus)
        if datetime.now() - last_time < timedelta(hours=24):
            await callback.answer("⏳ Бонус можно забрать раз в 24 часа!", show_alert=True)
            return
    
    # Начисляем бонус (от 50 до 300)
    bonus = random.randint(50, 300)
    update_balance(user_id, bonus)
    set_bonus_time(user_id, datetime.now().isoformat())
    
    await callback.message.edit_text(
        f"🎁 Поздравляю! Ты получил бонус {bonus} монет.\n"
        f"💰 Баланс: {balance + bonus}",
        reply_markup=main_menu()
    )
    await callback.answer()

# --- ИГРА "КОЛЕСО" (WHEEL) ---
@dp.callback_query(lambda c: c.data == "game_wheel")
async def game_wheel(callback: types.CallbackQuery):
    await callback.message.edit_text(
        "🎰 *Игра Колесо Фортуны*\n\n"
        "Выбери число от 1 до 3.\n"
        "Если выпадет твое число, ставка умножается на 2!\n\n"
        "Выбери сумму ставки:",
        reply_markup=bet_keyboard("wheel"),
        parse_mode="Markdown"
    )
    await callback.answer()

@dp.callback_query(lambda c: c.data.startswith("bet_wheel_"))
async def process_wheel_bet(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    bet_amount = int(callback.data.split("_")[2])
    balance, _ = get_user(user_id)
    
    if balance < bet_amount:
        await callback.answer("❌ Недостаточно средств!", show_alert=True)
        return
    
    # Списываем ставку
    update_balance(user_id, -bet_amount)
    
    # Генерация случайного числа и выигрыша
    user_choice = random.randint(1, 3)
    machine_choice = random.randint(1, 3)
    win = (user_choice == machine_choice)
    
    if win:
        winnings = bet_amount * 2
        update_balance(user_id, winnings)
        result_text = f"✅ Ты угадал! Выпало {machine_choice}.\nТвой выигрыш: {winnings} монет!"
    else:
        result_text = f"❌ Не угадал. Выпало {machine_choice}, а ты выбрал {user_choice}.\nТы проиграл {bet_amount} монет."
    
    new_balance, _ = get_user(user_id)
    await callback.message.edit_text(
        f"{result_text}\n\n💰 Новый баланс: {new_balance}",
        reply_markup=main_menu()
    )
    await callback.answer()

# --- ИГРА "КОСТИ" (DICE) ---
@dp.callback_query(lambda c: c.data == "game_dice")
async def game_dice(callback: types.CallbackQuery):
    await callback.message.edit_text(
        "🎲 *Игра Кости*\n\n"
        "Я брошу кубик (1-6).\n"
        "Угадай, выпадет **больше 3** или **меньше или равно 3**?\n\n"
        "Сначала выбери ставку:",
        reply_markup=bet_keyboard("dice"),
        parse_mode="Markdown"
    )
    await callback.answer()

@dp.callback_query(lambda c: c.data.startswith("bet_dice_"))
async def process_dice_bet(callback: types.CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    bet_amount = int(callback.data.split("_")[2])
    balance, _ = get_user(user_id)
    
    if balance < bet_amount:
        await callback.answer("❌ Недостаточно средств!", show_alert=True)
        return
    
    # Сохраняем ставку в состоянии
    await state.set_state(DiceState.waiting_choice)
    await state.update_data(bet=bet_amount)
    
    # Кнопки для выбора "Больше" или "Меньше"
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="⬆️ Больше 3", callback_data="dice_high"),
        InlineKeyboardButton(text="⬇️ Меньше или 3", callback_data="dice_low")
    )
    builder.row(InlineKeyboardButton(text="🔙 Назад", callback_data="back"))
    
    await callback.message.edit_text(
        f"🎲 Ставка {bet_amount} монет.\nТеперь выбери:",
        reply_markup=builder.as_markup()
    )
    await callback.answer()

@dp.callback_query(lambda c: c.data in ["dice_high", "dice_low"], state=DiceState.waiting_choice)
async def process_dice_choice(callback: types.CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    choice = callback.data  # dice_high или dice_low
    data = await state.get_data()
    bet_amount = data.get('bet', 10)
    
    # Бросок кубика
    dice_result = random.randint(1, 6)
    is_high = dice_result > 3
    
    # Проверка выбора
    if (choice == "dice_high" and is_high) or (choice == "dice_low" and not is_high):
        # Выигрыш
        winnings = bet_amount * 2
        update_balance(user_id, winnings)
        result_text = f"✅ Выпало {dice_result}. Ты выиграл {winnings} монет!"
    else:
        # Проигрыш (ставка уже списана при выборе ставки)
        result_text = f"❌ Выпало {dice_result}. Ты проиграл {bet_amount} монет."
    
    await state.clear()
    new_balance, _ = get_user(user_id)
    await callback.message.edit_text(
        f"{result_text}\n\n💰 Новый баланс: {new_balance}",
        reply_markup=main_menu()
    )
    await callback.answer()

# --- ЗАПУСК БОТА ---
async def main():
    init_db()
    print("Бот запущен...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
