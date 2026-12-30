import asyncio
import discord
from discord import app_commands
from discord.ext import commands
from deep_translator import GoogleTranslator
from langdetect import detect, DetectorFactory
import database

# Cố định seed để langdetect nhận diện ổn định hơn
DetectorFactory.seed = 0

# Bản đồ mã ngôn ngữ -> (Tên tiếng Việt, Emoji cờ)
LANG_INFO = {
    "vi": ("Tiếng Việt", "🇻🇳"),
    "en": ("English", "🇺🇸"),
    "ja": ("Tiếng Nhật", "🇯🇵"),
    "ko": ("Tiếng Hàn", "🇰🇷"),
    "zh-cn": ("Tiếng Trung (Giản thể)", "🇨🇳"),
    "zh-tw": ("Tiếng Trung (Phồn thể)", "🇹🇼"),
    "fr": ("Tiếng Pháp", "🇫🇷"),
    "de": ("Tiếng Đức", "🇩🇪"),
    "es": ("Tiếng Tây Ban Nha", "🇪🇸"),
    "pt": ("Tiếng Bồ Đào Nha", "🇵🇹"),
    "ru": ("Tiếng Nga", "🇷🇺"),
    "th": ("Tiếng Thái", "🇹🇭"),
    "id": ("Tiếng Indonesia", "🇮🇩"),
    "it": ("Tiếng Ý", "🇮🇹"),
    "nl": ("Tiếng Hà Lan", "🇳🇱"),
    "ar": ("Tiếng Ả Rập", "🇸🇦"),
    "hi": ("Tiếng Hindi", "🇮🇳"),
    "tr": ("Tiếng Thổ Nhĩ Kỳ", "🇹🇷"),
    "pl": ("Tiếng Ba Lan", "🇵🇱"),
    "sv": ("Tiếng Thụy Điển", "🇸🇪"),
    "uk": ("Tiếng Ukraina", "🇺🇦"),
    "tl": ("Tiếng Philippines", "🇵🇭"),
    "ms": ("Tiếng Mã Lai", "🇲🇾"),
}


def _get_lang_meta(code: str) -> tuple[str, str]:
    """Lấy (Tên ngôn ngữ, Emoji cờ) từ mã ngôn ngữ."""
    if not code:
        return ("Không xác định", "🌐")
    code_low = code.lower()
    if code_low in LANG_INFO:
        return LANG_INFO[code_low]
    # Thử rút gọn nếu có dạng xx-yy (ví dụ en-us -> en)
    short = code_low.split("-")[0]
    if short in LANG_INFO:
        return LANG_INFO[short]
    return (code.upper(), "🌐")


def _detect_and_translate(text: str, target_lang: str) -> tuple[str, str]:
    """Tự động phát hiện ngôn ngữ gốc và dịch sang ngôn ngữ đích."""
    try:
        src_code = detect(text)
    except Exception:
        src_code = ""

    translated = GoogleTranslator(source="auto", target=target_lang).translate(text)
    return src_code, translated


class TranslateCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.ctx_translate = app_commands.ContextMenu(
            name="Dịch tin nhắn",
            callback=self.translate_message,
        )
        self.bot.tree.add_command(self.ctx_translate)

    async def cog_unload(self):
        self.bot.tree.remove_command(
            self.ctx_translate.name,
            type=self.ctx_translate.type,
        )

    async def translate_message(
        self,
        interaction: discord.Interaction,
        message: discord.Message,
    ):
        content = (message.content or "").strip()
        if not content:
            return await interaction.response.send_message(
                "⚠️ Tin nhắn này không có văn bản để dịch!",
                ephemeral=True,
            )

        await interaction.response.defer(ephemeral=True)

        # Lấy ngôn ngữ đích: ưu tiên /kblang trong database, nếu chưa đặt thì xét theo Discord client
        db = database.get_cached_data()
        gid = str(interaction.guild.id) if interaction.guild else ""
        uid = str(interaction.user.id)
        saved_lang = db.get("user_langs", {}).get(gid, {}).get(uid)

        if saved_lang == "EN":
            target_code = "en"
        elif saved_lang == "VN":
            target_code = "vi"
        else:
            target_code = "vi" if interaction.locale == discord.Locale.vietnamese else "en"

        try:
            src_code, translated = await asyncio.to_thread(
                _detect_and_translate, content, target_code
            )
        except Exception as e:
            return await interaction.followup.send(
                f"❌ Không thể dịch tin nhắn lúc này: `{str(e)[:200]}`",
                ephemeral=True,
            )

        if not translated:
            return await interaction.followup.send(
                "⚠️ Không có kết quả dịch.",
                ephemeral=True,
            )

        src_name, src_flag = _get_lang_meta(src_code)
        dst_name, dst_flag = _get_lang_meta(target_code)

        # Giới hạn độ dài để không vượt quá 4096 ký tự của Embed description
        orig_display = content if len(content) <= 1800 else content[:1800] + "..."
        trans_display = translated if len(translated) <= 1800 else translated[:1800] + "..."

        description = (
            f"**Ngôn ngữ:** {src_name} • {src_flag}\n"
            f"{orig_display}\n\n"
            f"**Ngôn ngữ:** {dst_name} • {dst_flag}\n"
            f"{trans_display}"
        )

        embed = discord.Embed(
            description=description,
            color=discord.Color.blurple(),
        )
        embed.set_author(
            name=f"{message.author.display_name}",
            icon_url=message.author.display_avatar.url if message.author.display_avatar else None,
        )

        await interaction.followup.send(embed=embed, ephemeral=True)


async def setup(bot):
    await bot.add_cog(TranslateCog(bot))
