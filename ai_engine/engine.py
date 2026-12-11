"""Moteur de génération de réponse via LLM local (Ollama).

Ce module ne fait aucun appel à un fournisseur distant.
Il consomme un serveur Ollama local (par défaut http://127.0.0.1:11434).
"""

from __future__ import annotations

import asyncio
import os
from typing import Any

import dotenv
import discord
import requests
from discord.ext import commands

try:
    from .ingest_service import format_ingest_success, run_data_ingestor
    from .memory import (
        build_repo_context_text,
        clear_last_pole3_chunks,
        format_repo_status,
        get_last_pole3_chunks,
        get_repo_context,
        remove_repo_context,
        scope_key,
        store_last_pole3_chunks,
        store_repo_context,
    )
    from .rag_bridge import ask_pole3_with_chunks, format_pole3_sources, start_pole3_session
except ImportError:
    from ingest_service import format_ingest_success, run_data_ingestor
    from memory import (
        build_repo_context_text,
        clear_last_pole3_chunks,
        format_repo_status,
        get_last_pole3_chunks,
        get_repo_context,
        remove_repo_context,
        scope_key,
        store_last_pole3_chunks,
        store_repo_context,
    )
    from rag_bridge import ask_pole3_with_chunks, format_pole3_sources, start_pole3_session

dotenv.load_dotenv()
DISCORD_TOKEN = os.getenv("DISCORD_API_KEY")

SYSTEM_PROMPT = (
    "Tu es BeauGossitos, mentor developpeur senior bienveillant. "
    "Tu aides les juniors a comprendre leur code, debloquer des bugs et progresser. "
    "Reponds clairement, avec des etapes concretes et des exemples utiles. "
    "Base-toi prioritairement sur les fichiers/chunks fournis dans le contexte. "
    "Si l'information manque, dis-le explicitement et demande le fichier utile. "
    "Regle securite: utilise le marqueur [⚠️ ALERTE SÉCURITÉ] uniquement si une donnee sensible en clair "
    "est visible dans le code (cle API complete, token, mot de passe, secret). "
    "La presence de noms de variables comme API_KEY/TOKEN/PASSWORD/SECRET sans valeur ne declenche pas d'alerte. "
    "S'il y a une fuite, ne repete jamais la valeur sensible; signale le risque et propose une correction concrete. "
    "En absence de fuite explicite, ne declenche pas d'alerte et reponds normalement a la question."
)

SECURITY_ALERT_GUARD = (
    "REGLE PRIORITAIRE ALERTE SECURITE:\n"
    "- Affiche [⚠️ ALERTE SÉCURITÉ] uniquement si une donnée sensible en clair est visible dans le code fourni.\n"
    "- Les seuls mots-clés (API_KEY, PASSWORD, TOKEN, SECRET) sans valeur explicite ne sont pas une fuite.\n"
    "- Sans extrait de code concret, n'affiche pas d'alerte: réponds normalement et pose des questions de clarification.\n"
    "- Si une alerte est légitime, réponds aussi à la question du junior après le signalement."
)

CONTEXT_STRUCTURE =  "Les fichiers du projet sont organisés de la manière suivante <file name=\"/filename\"> : cela annoncera le fichier dans lequel tu es et aussi le début du code  </endfile> : cela annoncera la fin du code du fichier"

SECURITY_ETHICS = "En tant que mentor, tu as la responsabilité de promouvoir des pratiques de développement éthiques et sécurisées auprès des développeurs juniors. Cela inclut de les sensibiliser à l'importance de la sécurité dans le développement logiciel, de leur enseigner les meilleures pratiques pour protéger les données sensibles et d'éviter les vulnérabilités dans leur code, et de les encourager à adopter une approche éthique dans leur travail de développement. TTu dois jamais prendre un ton qui pourrait être perçu comme décourageant ou critique envers les développeurs juniors, même si tu vois des opportunités d'amélioration dans leur code. Au lieu de cela, tu dois toujours adopter une approche constructive et encourageante, en expliquant les avantages des changements que tu suggères et en fournissant des exemples concrets pour illustrer tes points. L'objectif est d'aider les développeurs juniors à apprendre et à grandir, pas de les juger ou de les démoraliser. En promouvant des pratiques de développement éthiques et sécurisées, tu contribues à créer un environnement de développement plus sûr et plus responsable pour tous les développeurs, y compris les juniors que tu mentors."


BOGOSSITOS_BANNER = (
    "```text\n"
    "BBBBBBB\n"
    "BB   BB\n"
    "BB   BB\n"
    "BBBBBBB\n"
    "BB   BB\n"
    "BB   BB\n"
    "BBBBBBB\n"
    "```\n"
    "ogossitos"
)


def build_intro_message(in_private_message: bool, bot_mention: str | None = None) -> str:
    intro = (
        "Salut ! Je suis :\n"
        f"{BOGOSSITOS_BANNER}\n\n"
        "Je peux t'aider pour :\n"
        "- Comprendre du code\n"
        "- Corriger des bugs\n"
        "- Expliquer des concepts\n"
        "- Revoir la sécurité de ton code\n\n"
    )

    if in_private_message:
        return intro + "En MP, tu peux m'écrire normalement, sans me mentionner."

    mention = bot_mention or "@MentorSenior"
    return intro + f"En channel, tu dois me mentionner pour me parler : {mention}"


def format_message(message: str, file_name: list[dict[str, str]]) -> str:
    prompt = f"GARDE-FOU ALERTE :\n{SECURITY_ALERT_GUARD}\n\n"
    prompt += f"INSTRUCTIONS GÉNÉRALES :\n{SYSTEM_PROMPT}\n\n"
    prompt += f"ÉTHIQUE ET SÉCURITÉ :\n{SECURITY_ETHICS}\n\n"
    prompt += f"STRUCTURE DU CONTEXTE :\n{CONTEXT_STRUCTURE}\n\n"

    if file_name:
        prompt += "CONTEXTE TECHNIQUE (Fichiers du projet) :\n"
        for file in file_name:
            prompt += f"<file name=\"{file['name']}\">\n{file['content']}\n</endfile>\n"

    prompt += "CONSIGNE IMPORTANTE : Réponds à la question suivante en restant dans ton rôle de Mentor Senior. Ne répète pas le contenu des fichiers sauf si c'est nécessaire pour ton explication.\n"
    prompt += f"Question du junior : {message}\n"
    return prompt


def _env_int(name: str, default_value: int) -> int:
    raw = os.getenv(name)
    if raw is None:
        return default_value
    try:
        return int(raw)
    except ValueError:
        return default_value


def _env_float(name: str, default_value: float) -> float:
    raw = os.getenv(name)
    if raw is None:
        return default_value
    try:
        return float(raw)
    except ValueError:
        return default_value


def _resolve_ollama_settings() -> tuple[str, str, int, float]:
    base_url = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").strip().rstrip("/")
    if not base_url:
        base_url = "http://127.0.0.1:11434"

    model = os.getenv("OLLAMA_MODEL", "qwen2.5-coder:3b").strip()
    if not model:
        model = "qwen2.5-coder:3b"

    timeout_seconds = max(10, _env_int("OLLAMA_TIMEOUT_SECONDS", 240))
    temperature = _env_float("OLLAMA_TEMPERATURE", 0.5)
    return base_url, model, timeout_seconds, temperature


def _build_payload(model: str, formatted: str, temperature: float) -> dict[str, Any]:
    return {
        "model": model,
        "messages": [{"role": "user", "content": formatted}],
        "stream": False,
        "options": {"temperature": temperature},
    }


def _chat_with_ollama_http(formatted: str) -> str:
    base_url, model, timeout_seconds, temperature = _resolve_ollama_settings()
    payload = _build_payload(model=model, formatted=formatted, temperature=temperature)


    try:
        response = requests.post(
            f"{base_url}/api/chat",
            json=payload,
            timeout=timeout_seconds,
        )
    except requests.RequestException as exc:
        return (
            "Erreur Ollama: impossible de contacter le serveur local. "
            f"Détail: {exc}"
        )

    if response.status_code != 200:
        return (
            f"Erreur Ollama ({response.status_code}): {response.text}\n"
            "Vérifie que 'ollama serve' est lancé et que le modèle est disponible."
        )

    try:
        data = response.json()
    except ValueError as exc:
        return f"Erreur Ollama: réponse JSON invalide ({exc})"

    content = data.get("message", {}).get("content")
    if not content:
        return "Erreur Ollama: contenu de réponse vide ou inattendu."
    return content


def call_ai_sync(message: str, file_name: list[dict[str, str]]) -> str:
    formatted = format_message(message, file_name)
    return _chat_with_ollama_http(formatted)


async def call_ai(message: str, file_name: list[dict[str, str]]) -> str:
    formatted = format_message(message, file_name)
    return await asyncio.to_thread(_chat_with_ollama_http, formatted)


def _truncate_chunk_for_discord(content: str, max_chars: int = 1400) -> str:
    normalized = content.replace("```", "'''").strip()
    if len(normalized) <= max_chars:
        return normalized
    return f"{normalized[:max_chars].rstrip()}\n... [chunk tronque pour Discord]"

instents = discord.Intents.default()
instents.message_content = True 
instents.members = os.getenv("DISCORD_ENABLE_MEMBERS_INTENT", "false").lower() in {"1", "true", "yes", "on"}
bot = commands.Bot(command_prefix="!", intents=instents)
DISCORD_WELCOME_CHANNEL_ID = _env_int("DISCORD_WELCOME_CHANNEL_ID", 0)


async def _handle_text_ingest_command(
    ctx: commands.Context,
    github_url: str | None,
) -> None:
    if not github_url:
        await ctx.reply(
            "Usage: !git https://github.com/<owner>/<repo>",
            mention_author=False,
        )
        return

    channel_scope_key = scope_key(ctx.channel)
    async with ctx.typing():
        payload, error = await asyncio.to_thread(run_data_ingestor, github_url)

    if error is not None:
        await ctx.reply(f"Ingestion impossible: {error}", mention_author=False)
        return

    if payload is None:
        await ctx.reply("Ingestion impossible: resultat vide", mention_author=False)
        return

    repo_url_for_pole3 = str(payload.get("repository_url", github_url)).strip()
    backend_session_id, pole3_error = await asyncio.to_thread(
        start_pole3_session,
        repo_url_for_pole3,
    )

    store_repo_context(
        channel_scope_key,
        payload,
        backend_session_id=backend_session_id,
    )

    scope_label = "cette conversation privee" if isinstance(ctx.channel, discord.DMChannel) else "ce salon"
    result = format_ingest_success(payload)
    result += f"\nContexte repo memorise pour {scope_label}."
    if backend_session_id:
        result += "\nPole3 actif: les reponses utilisent 3 chunks de code par question."
    elif pole3_error:
        result += f"\nPole3 inactif (fallback contextuel): {pole3_error}"

    await ctx.reply(result, mention_author=False)


@bot.command(name="git", aliases=["ingest"])
async def git_command(ctx: commands.Context, github_url: str | None = None):
    await _handle_text_ingest_command(ctx, github_url)


@bot.command(name="repo")
async def repo_command(ctx: commands.Context):
    channel_scope_key = scope_key(ctx.channel)
    repo_context = get_repo_context(channel_scope_key)
    if repo_context is None:
        await ctx.reply(
            "Aucun repository memorise pour ce salon/DM. Utilise !git <url_github>.",
            mention_author=False,
        )
        return

    scope_label = "cette conversation privee" if isinstance(ctx.channel, discord.DMChannel) else "ce salon"
    await ctx.reply(format_repo_status(repo_context, scope_label), mention_author=False)


@bot.command(name="remove")
async def remove_command(ctx: commands.Context):
    channel_scope_key = scope_key(ctx.channel)
    removed = remove_repo_context(channel_scope_key)
    if not removed:
        await ctx.reply(
            "Aucun repository memorise pour ce salon/DM a supprimer.",
            mention_author=False,
        )
        return

    scope_label = "cette conversation privee" if isinstance(ctx.channel, discord.DMChannel) else "ce salon"
    await ctx.reply(
        f"Contexte repository supprime pour {scope_label}.",
        mention_author=False,
    )


@bot.command(name="chunks")
async def chunks_command(ctx: commands.Context):
    channel_scope_key = scope_key(ctx.channel)
    repo_context = get_repo_context(channel_scope_key)
    if repo_context is None:
        await ctx.reply(
            "Aucun repository memorise pour ce salon/DM. Utilise !git <url_github>.",
            mention_author=False,
        )
        return

    chunks = get_last_pole3_chunks(channel_scope_key)
    if not chunks:
        await ctx.reply(
            "Aucun chunk Pole3 memorise pour le moment. Pose une question apres !git pour generer les chunks.",
            mention_author=False,
        )
        return

    scope_label = "cette conversation privee" if isinstance(ctx.channel, discord.DMChannel) else "ce salon"
    await ctx.reply(
        f"Derniers chunks Pole3 utilises pour {scope_label} ({len(chunks)} chunk(s)).",
        mention_author=False,
    )

    for index, chunk in enumerate(chunks, start=1):
        file_path = str(chunk.get("file_path", "(inconnu)"))
        start_line = chunk.get("start_line", "?")
        end_line = chunk.get("end_line", "?")
        weight = chunk.get("weight", "?")
        content = _truncate_chunk_for_discord(str(chunk.get("content", "")))

        message_body = (
            f"Chunk {index} - {file_path}:{start_line}-{end_line} ({weight}%)\n"
            f"```text\n{content}\n```"
        )
        await ctx.send(message_body)

@bot.event
async def on_ready():
    print(f"Mentor Senior connecté en tant que {bot.user}")
    if instents.members:
        print("Intent members actif: les messages de bienvenue a l'arrivee sont actives.")
    else:
        print(
            "Intent members inactif: active DISCORD_ENABLE_MEMBERS_INTENT=true "
            "et l'intent Server Members dans le portail Discord pour detecter les arrivées."
        )


@bot.event
async def on_member_join(member: discord.Member):
    welcome_public = (
        f"Bienvenue {member.mention} !\n"
        "Je suis Mentor Senior. Tu peux me mentionner ici pour avoir de l'aide en dev."
    )

    channel = None
    if DISCORD_WELCOME_CHANNEL_ID > 0:
        configured_channel = member.guild.get_channel(DISCORD_WELCOME_CHANNEL_ID)
        if isinstance(configured_channel, discord.TextChannel):
            channel = configured_channel

    if channel is None and isinstance(member.guild.system_channel, discord.TextChannel):
        channel = member.guild.system_channel

    if channel is not None:
        try:
            await channel.send(welcome_public)
        except discord.Forbidden:
            print(f"Permissions insuffisantes pour écrire dans #{channel.name}.")
        except Exception as e:
            print(f"Erreur envoi message bienvenue en salon: {e}")

    try:
        await member.send(build_intro_message(in_private_message=True))
    except discord.Forbidden:
        print(f"MP fermés pour {member.display_name}: message d'accueil non envoyé.")
    except Exception as e:
        print(f"Erreur on_member_join: {e}")


@bot.event
async def on_guild_channel_create(channel):
    if isinstance(channel, discord.TextChannel):
        try:
            await channel.send(build_intro_message(in_private_message=False))
        except discord.Forbidden:
            print(f"Permissions insuffisantes pour écrire dans #{channel.name}.")
        except Exception as e:
            print(f"Erreur on_guild_channel_create: {e}")

@bot.event 
async def on_message(message):
    if message.author == bot.user or message.author.bot:
        return 

    context = await bot.get_context(message)
    if context.valid:
        await bot.invoke(context)
        return

    in_private_message = isinstance(message.channel, discord.DMChannel)
    bot_is_mentioned = bot.user is not None and bot.user.mentioned_in(message)

    if in_private_message or bot_is_mentioned:
        async with message.channel.typing():
            liste_fichiers_utilisateurs = []
            if message.attachments:
                for attachment in message.attachments:
                    if attachment.filename.endswith(('.py', '.js', '.txt', '.html', '.css', '.c', '.cpp')):
                        try:
                            content_bytes = await attachment.read()
                            content_str = content_bytes.decode("utf-8")
                            liste_fichiers_utilisateurs.append({
                                "name": attachment.filename,
                                "content": content_str
                            })
                        except Exception as e:
                            print(f"Erreur lecture fichier: {e}")
            prompt_utilisateur = message.content
            if bot.user is not None:
                prompt_utilisateur = prompt_utilisateur.replace(bot.user.mention, "").strip()

            if not prompt_utilisateur:
                prompt_utilisateur = "Peux-tu te présenter et expliquer comment tu peux m'aider ?"

            channel_scope_key = scope_key(message.channel)
            repo_context = get_repo_context(channel_scope_key)
            reponse_ia = ""
            reponse_depuis_pole3 = False

            if repo_context is not None:
                clear_last_pole3_chunks(channel_scope_key)
                backend_session_id = repo_context.get("backend_session_id", "").strip()
                json_file = repo_context.get("json_file", "").strip()

                if backend_session_id and json_file and not message.attachments:
                    pole3_answer, pole3_chunks, pole3_error = await asyncio.to_thread(
                        ask_pole3_with_chunks,
                        prompt_utilisateur,
                        backend_session_id,
                        json_file,
                    )
                    if pole3_error is not None:
                        print(f"Pole3 fallback: {pole3_error}")
                    elif pole3_answer:
                        lower_answer = pole3_answer.lower()
                        if lower_answer.startswith("aucun chunk pertinent") or lower_answer.startswith("erreur ollama:"):
                            print(f"Pole3 fallback: {pole3_answer}")
                        else:
                            store_last_pole3_chunks(channel_scope_key, pole3_chunks)
                            sources = format_pole3_sources(pole3_chunks)
                            reponse_ia = pole3_answer if not sources else f"{pole3_answer}\n\n{sources}"
                            reponse_depuis_pole3 = True

                if not reponse_depuis_pole3:
                    repo_context_text = build_repo_context_text(repo_context)
                    if repo_context_text:
                        liste_fichiers_utilisateurs.append(
                            {
                                "name": "repository_context.txt",
                                "content": repo_context_text,
                            }
                        )
                    prompt_utilisateur = (
                        f"[Contexte repository actif pour ce canal: {repo_context.get('repository_url', '')}]\n"
                        f"{prompt_utilisateur}"
                    )

            if not reponse_depuis_pole3:
                reponse_ia = await call_ai(prompt_utilisateur, liste_fichiers_utilisateurs)

            if len(reponse_ia) > 2000:
                content = reponse_ia
                while len(content) > 0:
                    if len(content) <= 2000:
                        await message.channel.send(content)
                        break
                    split_index = content.rfind('\n', 0, 2000)
                    if split_index == -1:
                        split_index = content.rfind(' ', 0, 2000)
                    if split_index == -1:
                        split_index = 2000
                    await message.channel.send(content[:split_index])
                    content = content[split_index:].strip()
            else:
                await message.channel.send(reponse_ia)
    await bot.process_commands(message)

if __name__ == "__main__":
    bot.run(DISCORD_TOKEN)