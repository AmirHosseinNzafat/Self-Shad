#ساخت.شده.توسط.اهورا
#کمپانی.زرتآل
#𝒁𝒆𝒓𝑻𝒂𝒍

import asyncio
import json
import os
import random
import re
import time
import textwrap
import unicodedata

from pathlib import Path
from rich.console import Console
from rich.text import Text
from rich.panel import Panel
from rich.align import Align
from rich.progress import Progress, BarColumn, TextColumn
from maxrubika import Shad


console = Console()

SESSION_NAME = "ahura_listener"
PROFILE_FILE = Path("profile.json")

# اگر یکی از این واژه‌ها در متن یک گزینه باشد، آن گزینه ترجیح داده می‌شود.
# مقایسه پس از یکسان‌سازی حروف فارسی/عربی، فاصله‌ها و نیم‌فاصله انجام می‌شود.
ATTENDANCE_KEYWORDS = (
    "حاضر",
    "حاضرم",
    "حاضرین",
    "حاضری",
    "حاضر هستم",
    "من حاضر",
    "حاصر",
    "حاصرم",
    "حضور",
)

# از انتخاب گزینه‌هایی که صریحاً عدم حضور را می‌رسانند جلوگیری می‌کند.
NEGATIVE_ATTENDANCE_PHRASES = (
    "غایب",
    "غايب",
    "غیرحاضر",
    "غيرحاضر",
    "عدم حضور",
    "حاضر نیست",
    "حاضر نيست",
    "نیستم",
    "نيستم",
)

AUTO_REPLIES = {
    "حاضر": {
        "response": "سلام [ F ] ، حاضر",
        "cooldown": 3 * 60 * 60,
    },

    "خسته نباشید": {
        "response": "خسته نباشید!",
        "cooldown": 4 * 60 * 60,
    },
}

PURPLE = "\033[95m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
RED = "\033[91m"
RESET = "\033[0m"

processed_polls = set()
processed_messages = set()
reply_cooldowns = {}
event_lock = asyncio.Lock()


FONT = {
    "S": [
        "█████",
        "█    ",
        "█████",
        "    █",
        "█████",
    ],
    "E": [
        "█████",
        "█    ",
        "████ ",
        "█    ",
        "█████",
    ],
    "L": [
        "█    ",
        "█    ",
        "█    ",
        "█    ",
        "█████",
    ],
    "F": [
        "█████",
        "█    ",
        "████ ",
        "█    ",
        "█    ",
    ],
    "H": [
        "█   █",
        "█   █",
        "█████",
        "█   █",
        "█   █",
    ],
    "A": [
        " ███ ",
        "█   █",
        "█████",
        "█   █",
        "█   █",
    ],
    "D": [
        "████ ",
        "█   █",
        "█   █",
        "█   █",
        "████ ",
    ],
}


def normalize_fa(value):
    """یکسان‌سازی متن فارسی برای مقایسه‌ی کلمات کلیدی."""
    if value is None:
        return ""

    value = str(value)
    value = value.replace("ي", "ی").replace("ك", "ک")
    value = value.replace("\u0640", "")  # کشیده
    value = value.replace("\u200c", "")  # نیم‌فاصله
    value = value.replace("\u200f", "").replace("\u200e", "")

    normalized = []
    for char in value:
        if unicodedata.category(char) in ("Mn", "Cf"):
            continue
        if char.isspace() or unicodedata.category(char).startswith("P"):
            continue
        normalized.append(char)

    return "".join(normalized).strip().lower()


NORMALIZED_ATTENDANCE_KEYWORDS = tuple(
    normalize_fa(word) for word in ATTENDANCE_KEYWORDS
)
NORMALIZED_NEGATIVE_PHRASES = tuple(
    normalize_fa(phrase) for phrase in NEGATIVE_ATTENDANCE_PHRASES
)


def get_option_text(option):
    """متن گزینه را از قالب‌های رایج خروجی API استخراج می‌کند."""
    if isinstance(option, str):
        return option

    if isinstance(option, dict):
        for key in (
            "text",
            "title",
            "name",
            "option_text",
            "value",
            "label",
        ):
            value = option.get(key)
            if isinstance(value, str):
                return value

        return ""

    for key in (
        "text",
        "title",
        "name",
        "option_text",
        "value",
        "label",
    ):
        value = getattr(option, key, None)
        if isinstance(value, str):
            return value

    return ""


def is_attendance_option(option_text):
    """تشخیص گزینه‌ی حضور، با جلوگیری از تطبیق عبارت‌های منفی."""
    normalized = normalize_fa(option_text)
    if not normalized:
        return False

    if any(
        negative in normalized
        for negative in NORMALIZED_NEGATIVE_PHRASES
    ):
        return False

    return any(
        keyword and keyword in normalized
        for keyword in NORMALIZED_ATTENDANCE_KEYWORDS
    )


def choose_poll_option(options):
    """
    ابتدا اولین گزینه‌ی حاوی عبارت حضور را انتخاب می‌کند.
    اگر هیچ گزینه‌ای قابل تشخیص نبود، یک گزینه را تصادفی برمی‌گزیند.
    خروجی: (index, reason)
    """
    if not isinstance(options, (list, tuple)) or not options:
        return None, "no_options"

    for index, option in enumerate(options):
        option_text = get_option_text(option)
        if is_attendance_option(option_text):
            return index, "attendance_match"

    return random.randrange(len(options)), "random_fallback"


def show_logo():

    parts = [
        ("SELF", "bold white"),
        ("S", "bold green"),
        ("ha", "bold yellow"),
        ("d", "bold white"),
    ]

    lines = [Text() for _ in range(5)]

    for word, style in parts:

        for row in range(5):

            for char in word:

                lines[row].append(
                    FONT[char.upper()][row] + "  ",
                    style=style
                )

            lines[row].append("   ")

    console.print()

    for line in lines:
        console.print(
            Align.center(line)
        )

    console.print()

    console.print(
        Align.center(
            Text("SELF SHAD AUTOMATION", style="bold white")
        )
    )

    console.print(
        Align.center(
            Text("Developed by Ahora | ZerTal", style="cyan")
        )
    )

    console.print()

    links = (
        "[bold white]TELEGRAM[/bold white]  https://t.me/Zertal_ir\n"
        "[bold white]RUBIKA[/bold white]    rubika.ir/zertal_ir\n"
        "[bold white]GITHUB[/bold white]   @Ahora-ir"
    )

    console.print(
        Panel(
            Align.center(links),
            title="[bold green]CONTACT[/bold green]",
            border_style="bright_blue",
            padding=(1, 3)
        )
    )

    console.print()


def load_profile():

    if PROFILE_FILE.exists():

        try:
            with PROFILE_FILE.open(
                "r",
                encoding="utf-8"
            ) as file:

                data = json.load(file)

            name = data.get("full_name", "").strip()

            if len(name.split()) >= 2:
                return name

        except Exception:
            pass

    return None


def save_profile(name):

    data = {
        "full_name": name
    }

    with PROFILE_FILE.open(
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            data,
            file,
            ensure_ascii=False,
            indent=4
        )


def get_profile_name():

    name = load_profile()

    if name:
        console.print(
            f"[bold green][+][/bold green] Profile loaded: [bold white]{name}[/bold white]"
        )
        return name

    console.print()
    console.print(
        "[bold red]REQUIRED[/bold red]  [bold white]FULL NAME[/bold white]"
    )

    while True:

        name = console.input(
            "[bold cyan]First and last name:[/bold cyan] "
        ).strip()

        if len(name.split()) >= 2:
            break

        console.print(
            "[bold red][!][/bold red] Please enter your first and last name."
        )

    save_profile(name)

    console.print(
        "[bold green][+][/bold green] Profile saved successfully."
    )

    return name


def loading_screen():

    console.print()

    with Progress(
        TextColumn("[bold cyan]Initializing SELF SHAD"),
        BarColumn(bar_width=32),
        TextColumn("[bold green]{task.percentage:>3.0f}%"),
        console=console
    ) as progress:

        task = progress.add_task(
            "Loading",
            total=100
        )

        for _ in range(40):
            time.sleep(0.1)
            progress.update(task, advance=2.5)


def to_dict(value):

    if hasattr(value, "to_dict"):
        result = value.to_dict()
        return result if isinstance(result, dict) else {}

    if isinstance(value, dict):
        return value

    return {}


def display_box(title, data, color):

    content = json.dumps(
        data,
        ensure_ascii=False,
        indent=2,
        default=str
    )

    width = 74
    inner_width = width - 4

    print()
    print(color + "╭" + "─" * (width - 2) + "╮" + RESET)

    title_line = f" {title} ".center(
        width - 2,
        "─"
    )

    print(
        color + "│" + title_line + "│" + RESET
    )

    for original_line in content.splitlines():

        wrapped = textwrap.wrap(
            original_line,
            width=inner_width,
            replace_whitespace=False,
            drop_whitespace=False,
            break_long_words=True,
            break_on_hyphens=False
        )

        if not wrapped:
            wrapped = [""]

        for line in wrapped:

            padding = max(
                0,
                inner_width - len(line)
            )

            print(
                color
                + "│ "
                + line
                + " " * padding
                + " │"
                + RESET
            )

    print(
        color + "╰" + "─" * (width - 2) + "╯" + RESET
    )

    print()


async def main():

    os.system("cls" if os.name == "nt" else "clear")

    show_logo()

    bot = Shad(
        session=SESSION_NAME,
        platform="shad_web",
        api_version=6,
        show_welcome=False
    )

    profile_name = None

    @bot.on_new_message()
    async def message_handler(event):

        raw = event.original_data

        if not isinstance(raw, dict):
            return

        # فقط رویداد پیام جدید؛ تاریخچه‌ی چت‌ها واکشی نمی‌شود.
        if raw.get("action") != "New":
            return

        chat_guid = raw.get("object_guid", "")

        # مانند نسخه‌ی اصلی، فقط گروه‌های شاد پردازش می‌شوند.
        if not isinstance(chat_guid, str) or not chat_guid.startswith("g0"):
            return

        message = raw.get("message", {})

        if not isinstance(message, dict):
            return

        message_id = str(
            message.get("message_id")
            or raw.get("message_id")
            or ""
        )

        message_type = message.get("type")

        if message_type in ("Poll", "Poll2"):

            poll = message.get("poll")

            if not isinstance(poll, dict):
                return

            poll_id = poll.get("poll_id")

            if poll_id is None:
                return

            printable = dict(raw)
            printable.pop("client", None)

            display_box(
                "NEW POLL EVENT",
                printable,
                GREEN
            )

            async with event_lock:

                if poll_id in processed_polls:
                    print(
                        YELLOW
                        + "[SKIP] Poll event was already processed."
                        + RESET
                    )
                    return

                # علامت‌گذاری قبل از درخواست شبکه، برای جلوگیری از رأی تکراری
                # در صورت دریافت هم‌زمان رویداد تکراری.
                processed_polls.add(poll_id)

                try:

                    status_result = await bot.get_poll_status(
                        poll_id
                    )

                    status_data = to_dict(status_result)
                    poll_status = status_data.get("poll_status", {})

                    if not isinstance(poll_status, dict):
                        poll_status = to_dict(poll_status)

                    selection_index = poll_status.get(
                        "selection_index"
                    )

                    if selection_index != -1:

                        print(
                            YELLOW
                            + "[SKIP] Account has already voted (or status is unknown)."
                            + RESET
                        )

                        return

                    options = poll.get("options", [])

                    if not isinstance(options, (list, tuple)) or not options:
                        print(
                            RED
                            + "[ERROR] Poll has no readable options."
                            + RESET
                        )
                        return

                    selected_index, reason = choose_poll_option(options)

                    if selected_index is None:
                        print(
                            RED
                            + "[ERROR] Could not determine a valid option."
                            + RESET
                        )
                        return

                    selected_text = get_option_text(options[selected_index])

                    if reason == "attendance_match":
                        print(
                            GREEN
                            + f"[AUTO VOTE] Attendance option found: {selected_text}"
                            + RESET
                        )
                    else:
                        print(
                            YELLOW
                            + "[AUTO VOTE] No attendance option recognized; choosing a random option."
                            + RESET
                        )
                        print(
                            YELLOW
                            + f"[RANDOM OPTION] Index: {selected_index} | Text: {selected_text or '[unreadable]'}"
                            + RESET
                        )

                    vote_result = await bot.vote_poll(
                        poll_id=poll_id,
                        selection_index=selected_index
                    )

                    display_box(
                        "AUTO VOTE RESULT",
                        to_dict(vote_result),
                        GREEN
                    )

                except Exception as error:

                    print(
                        RED
                        + f"[VOTE ERROR] {type(error).__name__}: {error}"
                        + RESET
                    )

            return

        if message_type == "Text":

            text = message.get("text", "")

            if not isinstance(text, str) or not text:
                return

            if getattr(event, "is_me", False):
                return

            author_guid = message.get(
                "author_object_guid"
            )

            if author_guid == getattr(bot, "guid", None):
                return

            async with event_lock:

                if (
                    message_id
                    and message_id in processed_messages
                ):
                    return

                current_time = time.monotonic()

                for keyword, config in AUTO_REPLIES.items():

                    if keyword not in text:
                        continue

                    cooldown_key = (
                        chat_guid,
                        keyword
                    )

                    last_reply = reply_cooldowns.get(
                        cooldown_key,
                        0
                    )

                    cooldown = config["cooldown"]

                    if current_time - last_reply < cooldown:
                        continue

                    reply = config["response"].replace(
                        "[ F ]",
                        profile_name or ""
                    )

                    printable = dict(raw)
                    printable.pop("client", None)

                    display_box(
                        f"MATCHED KEYWORD: {keyword}",
                        printable,
                        PURPLE
                    )

                    try:

                        await bot.send_message(
                            chat=chat_guid,
                            text=reply,
                            reply_to_message_id=message_id or None
                        )

                        reply_cooldowns[cooldown_key] = (
                            time.monotonic()
                        )

                        if message_id:
                            processed_messages.add(message_id)

                        print(
                            PURPLE
                            + f"[AUTO REPLY] Keyword: {keyword}"
                            + RESET
                        )

                        print(
                            PURPLE
                            + f"[AUTO REPLY] Response: {reply}"
                            + RESET
                        )

                    except Exception as error:

                        print(
                            RED
                            + f"[REPLY ERROR] {type(error).__name__}: {error}"
                            + RESET
                        )

                    break

    try:

        console.print(
            "[bold yellow][*][/bold yellow] Connecting to Shad..."
        )

        await bot.start()

        console.print(
            "[bold green][+][/bold green] Account connected successfully."
        )

        profile_name = get_profile_name()

        loading_screen()

        chats_result = await bot.get_chats(
            all_pages=True
        )

        chats_data = to_dict(chats_result)
        chats = chats_data.get("chats", [])

        group_count = 0

        for chat in chats:

            if isinstance(chat, dict):
                guid = chat.get("object_guid", "")
            else:
                guid = getattr(chat, "object_guid", "")

            if guid and guid.startswith("g0"):
                group_count += 1

        console.print()
        console.print(
            "[bold green][+][/bold green] SELF SHAD activated successfully."
        )
        console.print(
            f"[bold green][+][/bold green] Detected groups: [bold white]{group_count}[/bold white]"
        )
        console.print(
            "[bold cyan][i][/bold cyan] New group polls received after listener startup will be processed."
        )
        console.print(
            "[bold yellow][-][/bold yellow] Stop command: [bold white]CTRL + C[/bold white]"
        )
        console.print()

        await bot.run()

    except KeyboardInterrupt:

        console.print(
            "\n[bold yellow][-][/bold yellow] SELF SHAD stopped."
        )

    except Exception as error:

        console.print(
            f"[bold red][ERROR][/bold red] {type(error).__name__}: {error}"
        )

    finally:

        try:
            await bot.close()
        except Exception:
            pass


if __name__ == "__main__":
    asyncio.run(main())
