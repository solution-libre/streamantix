"""Tests for command parsing, prefix configuration, and permission checks (bot.bot)."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from bot.bot import StreamantixBot, _validate_prefix, _validate_cooldown, _validate_difficulty, _VALID_GUESS_RE
from game.state import Difficulty, GameState
from tests.conftest import make_bot, make_ctx


# Underlying async function behind the @commands.command() decorator
_setprefix_fn = StreamantixBot.setprefix._callback


# ---------------------------------------------------------------------------
# Prefix validation (pure function — no Twitch connection needed)
# ---------------------------------------------------------------------------

class TestPrefixValidation:
    def test_default_prefix_is_valid(self):
        assert _validate_prefix("!sx") is None

    def test_single_char_prefix_is_valid(self):
        assert _validate_prefix("!") is None

    def test_prefix_at_max_length_is_valid(self):
        assert _validate_prefix("a" * 10) is None

    def test_none_prefix_is_invalid(self):
        assert _validate_prefix(None) is not None

    def test_empty_prefix_is_invalid(self):
        assert _validate_prefix("") is not None

    def test_prefix_with_whitespace_is_invalid(self):
        assert _validate_prefix("! sx") is not None

    def test_prefix_with_only_spaces_is_invalid(self):
        assert _validate_prefix("   ") is not None

    def test_too_long_prefix_is_invalid(self):
        assert _validate_prefix("a" * 11) is not None


# ---------------------------------------------------------------------------
# Default prefix configuration
# ---------------------------------------------------------------------------

class TestCommandParsing:
    def test_default_prefix_stored_on_bot(self):
        """Bot stores the prefix passed at construction time."""
        bot = make_bot("!sx")
        assert bot._command_prefix == "!sx"

    def test_custom_prefix_stored_on_bot(self):
        """Bot stores a custom prefix passed at construction time."""
        bot = make_bot("?")
        assert bot._command_prefix == "?"

    def test_guess_command_ignores_extra_args(self):
        """The guess command exists and is callable (smoke test)."""
        assert callable(StreamantixBot.guess._callback)

    def test_unknown_command_is_ignored(self):
        """Commands are registered by name; unknown ones simply won't exist."""
        assert not hasattr(StreamantixBot, "nonexistent_command")


# ---------------------------------------------------------------------------
# setprefix — permission checks
# ---------------------------------------------------------------------------

class TestPermissionChecks:
    async def test_moderator_can_change_prefix(self):
        bot = make_bot("!sx")
        ctx = make_ctx(is_mod=True)
        await _setprefix_fn(bot, ctx, "?")
        assert bot._command_prefix == "?"
        ctx.send.assert_called_once()

    async def test_broadcaster_can_change_prefix(self):
        bot = make_bot("!sx")
        ctx = make_ctx(is_broadcaster=True)
        await _setprefix_fn(bot, ctx, "?")
        assert bot._command_prefix == "?"
        ctx.send.assert_called_once()

    async def test_regular_user_cannot_change_prefix(self):
        bot = make_bot("!sx")
        ctx = make_ctx()  # neither mod nor broadcaster
        await _setprefix_fn(bot, ctx, "?")
        assert bot._command_prefix == "!sx"  # unchanged
        ctx.send.assert_called_once()
        assert "moderator" in ctx.send.call_args[0][0].lower()

    async def test_any_user_can_guess(self):
        """Guess command does not perform permission checks (smoke test)."""
        assert callable(StreamantixBot.guess._callback)


# ---------------------------------------------------------------------------
# setprefix — invalid prefix rejection
# ---------------------------------------------------------------------------

class TestSetprefixValidation:
    async def test_empty_prefix_rejected(self):
        bot = make_bot("!sx")
        ctx = make_ctx(is_mod=True)
        await _setprefix_fn(bot, ctx, "")
        assert bot._command_prefix == "!sx"

    async def test_no_prefix_argument_rejected(self):
        bot = make_bot("!sx")
        ctx = make_ctx(is_mod=True)
        # default value for new_prefix is ""
        await _setprefix_fn(bot, ctx)
        assert bot._command_prefix == "!sx"

    async def test_prefix_with_spaces_rejected(self):
        bot = make_bot("!sx")
        ctx = make_ctx(is_mod=True)
        await _setprefix_fn(bot, ctx, "! sx")
        assert bot._command_prefix == "!sx"

    async def test_too_long_prefix_rejected(self):
        bot = make_bot("!sx")
        ctx = make_ctx(is_mod=True)
        await _setprefix_fn(bot, ctx, "a" * 11)
        assert bot._command_prefix == "!sx"

    async def test_invalid_prefix_sends_error_message(self):
        bot = make_bot("!sx")
        ctx = make_ctx(is_mod=True)
        await _setprefix_fn(bot, ctx, "bad prefix")
        ctx.send.assert_called_once()
        assert "invalid" in ctx.send.call_args[0][0].lower()


# ---------------------------------------------------------------------------
# setprefix — successful change (session persistence)
# ---------------------------------------------------------------------------

class TestCooldownEnforcement:
    """Prefix changes take effect immediately for all subsequent commands."""

    async def test_prefix_change_persists_in_session(self):
        bot = make_bot("!sx")
        ctx = make_ctx(is_mod=True)
        await _setprefix_fn(bot, ctx, "?")
        assert bot._command_prefix == "?"
        # A second change uses the updated prefix as "old"
        ctx2 = make_ctx(is_mod=True)
        await _setprefix_fn(bot, ctx2, "!new")
        assert bot._command_prefix == "!new"

    async def test_prefix_change_confirmation_message_contains_both_prefixes(self):
        bot = make_bot("!sx")
        ctx = make_ctx(is_mod=True)
        await _setprefix_fn(bot, ctx, "?")
        message = ctx.send.call_args[0][0]
        assert "!sx" in message
        assert "?" in message


# ---------------------------------------------------------------------------
# Cooldown validation (pure function)
# ---------------------------------------------------------------------------

class TestCooldownValidation:
    def test_zero_is_valid(self):
        assert _validate_cooldown("0") is None

    def test_positive_integer_is_valid(self):
        assert _validate_cooldown("10") is None

    def test_negative_is_invalid(self):
        assert _validate_cooldown("-1") is not None

    def test_non_integer_is_invalid(self):
        assert _validate_cooldown("abc") is not None

    def test_float_is_invalid(self):
        assert _validate_cooldown("2.5") is not None

    def test_empty_string_is_invalid(self):
        assert _validate_cooldown("") is not None


# ---------------------------------------------------------------------------
# setcooldown command
# ---------------------------------------------------------------------------

_setcooldown_fn = StreamantixBot.setcooldown._callback


class TestSetcooldownPermissions:
    async def test_moderator_can_set_cooldown(self):
        bot = make_bot()
        ctx = make_ctx(is_mod=True)
        await _setcooldown_fn(bot, ctx, "10")
        assert bot._cooldown.duration == 10
        ctx.send.assert_called_once()

    async def test_broadcaster_can_set_cooldown(self):
        bot = make_bot()
        ctx = make_ctx(is_broadcaster=True)
        await _setcooldown_fn(bot, ctx, "10")
        assert bot._cooldown.duration == 10
        ctx.send.assert_called_once()

    async def test_regular_user_cannot_set_cooldown(self):
        bot = make_bot()
        ctx = make_ctx()
        await _setcooldown_fn(bot, ctx, "10")
        assert bot._cooldown.duration == 5  # unchanged
        ctx.send.assert_called_once()
        assert "moderator" in ctx.send.call_args[0][0].lower()


class TestSetcooldownValidation:
    async def test_valid_cooldown_is_applied(self):
        bot = make_bot()
        ctx = make_ctx(is_mod=True)
        await _setcooldown_fn(bot, ctx, "20")
        assert bot._cooldown.duration == 20

    async def test_zero_cooldown_is_accepted(self):
        bot = make_bot()
        ctx = make_ctx(is_mod=True)
        await _setcooldown_fn(bot, ctx, "0")
        assert bot._cooldown.duration == 0

    async def test_invalid_cooldown_sends_error(self):
        bot = make_bot()
        ctx = make_ctx(is_mod=True)
        await _setcooldown_fn(bot, ctx, "bad")
        assert bot._cooldown.duration == 5  # unchanged
        ctx.send.assert_called_once()
        assert "invalid" in ctx.send.call_args[0][0].lower()

    async def test_negative_cooldown_rejected(self):
        bot = make_bot()
        ctx = make_ctx(is_mod=True)
        await _setcooldown_fn(bot, ctx, "-1")
        assert bot._cooldown.duration == 5  # unchanged

    async def test_confirmation_message_contains_value(self):
        bot = make_bot()
        ctx = make_ctx(is_mod=True)
        await _setcooldown_fn(bot, ctx, "7")
        assert "7" in ctx.send.call_args[0][0]


# ---------------------------------------------------------------------------
# guess — cooldown enforcement
# ---------------------------------------------------------------------------

_guess_fn = StreamantixBot.guess._callback


class TestGuessCooldownEnforcement:
    async def test_guess_blocked_during_cooldown(self):
        bot = make_bot(cooldown=30)
        ctx = make_ctx()
        ctx.author.name = "alice"
        bot._cooldown.record("alice")  # simulate a recent guess by this user
        await _guess_fn(bot, ctx)
        message = ctx.send.call_args[0][0]
        assert "wait" in message.lower()

    async def test_guess_allowed_when_not_on_cooldown(self):
        bot = make_bot(cooldown=0)
        ctx = make_ctx()
        ctx.author.name = "alice"
        await _guess_fn(bot, ctx)
        message = ctx.send.call_args[0][0]
        assert "wait" not in message.lower()

    async def test_guess_records_cooldown(self):
        bot = make_bot(cooldown=30)
        ctx = make_ctx()
        ctx.author.name = "alice"
        assert not bot._cooldown.is_on_cooldown("alice")
        await _guess_fn(bot, ctx)
        assert bot._cooldown.is_on_cooldown("alice")

    async def test_blocked_guess_message_mentions_seconds(self):
        bot = make_bot(cooldown=30)
        ctx = make_ctx()
        ctx.author.name = "alice"
        bot._cooldown.record("alice")
        await _guess_fn(bot, ctx)
        message = ctx.send.call_args[0][0]
        assert "second" in message.lower()

    async def test_different_users_have_independent_cooldowns(self):
        """One user being on cooldown must not block another user."""
        bot = make_bot(cooldown=30)
        ctx_alice = make_ctx()
        ctx_alice.author.name = "alice"
        ctx_bob = make_ctx()
        ctx_bob.author.name = "bob"
        bot._cooldown.record("alice")  # only alice is on cooldown
        assert bot._cooldown.is_on_cooldown("alice")
        assert not bot._cooldown.is_on_cooldown("bob")
        # Bob should be allowed to guess despite alice being on cooldown
        await _guess_fn(bot, ctx_bob)
        message = ctx_bob.send.call_args[0][0]
        assert "wait" not in message.lower()


# ---------------------------------------------------------------------------
# guess — game routing
# ---------------------------------------------------------------------------


class _FixedScorer:
    """Deterministic scorer: returns 0.5 for any non-exact guess."""

    def score_guess(self, guess: str, target: str) -> float | None:
        from game.word_utils import clean_word
        if clean_word(guess) == clean_word(target):
            return 1.0
        return 0.5


class TestGuessRouting:
    async def test_guess_without_word_sends_usage_hint(self):
        bot = make_bot(cooldown=0)
        ctx = make_ctx()
        await _guess_fn(bot, ctx)
        message = ctx.send.call_args[0][0]
        assert "provide" in message.lower() or "usage" in message.lower()

    async def test_guess_without_active_game_sends_error(self):
        bot = make_bot(cooldown=0)
        ctx = make_ctx()
        ctx.author.name = "alice"
        await _guess_fn(bot, ctx, "chat")
        message = ctx.send.call_args[0][0]
        assert "no game" in message.lower()

    async def test_guess_exact_match_announces_winner(self):
        bot = make_bot(cooldown=0)
        bot._game_state.start_new_game("chat", Difficulty.EASY)
        ctx = make_ctx()
        ctx.author.name = "alice"
        await _guess_fn(bot, ctx, "chat")
        message = ctx.send.call_args[0][0]
        assert "alice" in message.lower()
        assert "chat" in message.lower()

    async def test_guess_near_match_shows_similarity(self):
        bot = make_bot(cooldown=0)
        bot._game_state = GameState(scorer=_FixedScorer())
        bot._game_state.start_new_game("chat", Difficulty.EASY)
        ctx = make_ctx()
        ctx.author.name = "alice"
        await _guess_fn(bot, ctx, "chien")
        message = ctx.send.call_args[0][0]
        assert "%" in message

    async def test_guess_percentage_uses_floor_not_round(self):
        """Chat must use floor() so that near-100% percentiles never display as 100%.

        A scorer returning 0.998 gives round()=100 but floor()=99; floor must be used
        so that 100% is reserved exclusively for the exact-match win message.
        """

        class _NearHundredScorer:
            """Returns 0.998 so that round() gives 100% but floor() gives 99%."""

            def score_guess(self, guess: str, target: str) -> float | None:
                from game.word_utils import clean_word
                if clean_word(guess) == clean_word(target):
                    return 1.0
                return 0.998

        bot = make_bot(cooldown=0)
        bot._game_state = GameState(scorer=_NearHundredScorer())
        bot._game_state.start_new_game("chat", Difficulty.EASY)
        ctx = make_ctx()
        ctx.author.name = "alice"
        await _guess_fn(bot, ctx, "chien")
        message = ctx.send.call_args[0][0]
        assert "99%" in message, f"Expected 99% (floor), got: {message}"
        assert "100%" not in message, f"100% must be reserved for exact matches, got: {message}"

    async def test_guess_percentage_uses_floor_truncation(self):
        """Floor truncates toward zero: 0.475 * 100 = 47, not 48."""

        class _FloorScorer:
            """Returns 0.475 so that floor gives 47% but round gives 48%."""

            def score_guess(self, guess: str, target: str) -> float | None:
                from game.word_utils import clean_word
                if clean_word(guess) == clean_word(target):
                    return 1.0
                return 0.475

        bot = make_bot(cooldown=0)
        bot._game_state = GameState(scorer=_FloorScorer())
        bot._game_state.start_new_game("chat", Difficulty.EASY)
        ctx = make_ctx()
        ctx.author.name = "alice"
        await _guess_fn(bot, ctx, "chien")
        message = ctx.send.call_args[0][0]
        assert "47%" in message, f"Expected 47% (floor), got: {message}"

    async def test_guess_unknown_word_reports_vocabulary_miss(self):
        bot = make_bot(cooldown=0)
        bot._game_state.start_new_game("chat", Difficulty.EASY)
        ctx = make_ctx()
        ctx.author.name = "alice"
        # No scorer, so non-exact guess produces score=None
        await _guess_fn(bot, ctx, "unknownword")
        message = ctx.send.call_args[0][0]
        assert "vocabulary" in message.lower()

    async def test_guess_already_cited_word_with_score_sends_distinct_message(self):
        bot = make_bot(cooldown=0)
        bot._game_state = GameState(scorer=_FixedScorer())
        bot._game_state.start_new_game("chat", Difficulty.EASY)
        ctx = make_ctx()
        ctx.author.name = "alice"
        # First submission of "chien"
        await _guess_fn(bot, ctx, "chien")
        # Second submission of the same word
        ctx2 = make_ctx()
        ctx2.author.name = "bob"
        await _guess_fn(bot, ctx2, "chien")
        message = ctx2.send.call_args[0][0]
        assert "already" in message.lower()
        assert "%" in message

    async def test_guess_already_cited_word_without_score_sends_distinct_message(self):
        bot = make_bot(cooldown=0)
        bot._game_state.start_new_game("chat", Difficulty.EASY)
        ctx = make_ctx()
        ctx.author.name = "alice"
        # No scorer, so non-exact guess produces score=None
        await _guess_fn(bot, ctx, "unknownword")
        ctx2 = make_ctx()
        ctx2.author.name = "bob"
        await _guess_fn(bot, ctx2, "unknownword")
        message = ctx2.send.call_args[0][0]
        assert "already" in message.lower()

    async def test_guess_exact_match_not_reported_as_already_cited(self):
        """Re-guessing the winning word after game is won should show an already-found message."""
        bot = make_bot(cooldown=0)
        bot._game_state = GameState(scorer=_FixedScorer())
        bot._game_state.start_new_game("chat", Difficulty.EASY)
        ctx = make_ctx()
        ctx.author.name = "alice"
        # Someone submits the winning word first (game won)
        await _guess_fn(bot, ctx, "chat")
        # Another user submits the same winning word again
        ctx2 = make_ctx()
        ctx2.author.name = "bob"
        await _guess_fn(bot, ctx2, "chat")
        message = ctx2.send.call_args[0][0]
        # Should show "already found by alice" message, not "already cited" or a new win
        assert "alice" in message.lower()
        assert "chat" in message.lower()
        assert "bob" not in message.lower()



# ---------------------------------------------------------------------------
# event_error
# ---------------------------------------------------------------------------


class TestEventError:
    async def test_event_error_does_not_raise(self):
        """event_error should swallow exceptions without crashing."""
        bot = make_bot()
        await bot.event_error(RuntimeError("connection lost"))

    async def test_event_error_with_data_does_not_raise(self):
        bot = make_bot()
        await bot.event_error(RuntimeError("reconnecting"), data="some data")


# ---------------------------------------------------------------------------
# help command
# ---------------------------------------------------------------------------

_help_fn = StreamantixBot.help._callback


class TestHelpCommand:
    async def test_help_sends_message(self):
        bot = make_bot()
        ctx = make_ctx()
        await _help_fn(bot, ctx)
        ctx.send.assert_called_once()

    async def test_help_message_mentions_commands(self):
        bot = make_bot()
        ctx = make_ctx()
        await _help_fn(bot, ctx)
        message = ctx.send.call_args[0][0]
        for keyword in ("help", "start", "guess", "setprefix", "setcooldown", "hint", "top", "status", "setdifficulty"):
            assert keyword in message


# ---------------------------------------------------------------------------
# guess — word character validation (regex unit tests)
# ---------------------------------------------------------------------------


class TestGuessWordValidationRegex:
    """Unit tests for _VALID_GUESS_RE (no Twitch connection needed)."""

    def test_plain_ascii_word(self):
        assert _VALID_GUESS_RE.match("bonjour")

    def test_accented_french_chars(self):
        assert _VALID_GUESS_RE.match("étoile")
        assert _VALID_GUESS_RE.match("château")
        assert _VALID_GUESS_RE.match("forêt")
        assert _VALID_GUESS_RE.match("naïf")
        assert _VALID_GUESS_RE.match("ça")

    def test_compound_word_with_hyphen(self):
        assert _VALID_GUESS_RE.match("arc-en-ciel")
        assert _VALID_GUESS_RE.match("après-midi")

    def test_leading_hyphen_rejected(self):
        assert not _VALID_GUESS_RE.match("-mot")

    def test_trailing_hyphen_rejected(self):
        assert not _VALID_GUESS_RE.match("mot-")

    def test_consecutive_hyphens_rejected(self):
        assert not _VALID_GUESS_RE.match("mot--mot")

    def test_only_hyphens_rejected(self):
        assert not _VALID_GUESS_RE.match("---")

    def test_digit_rejected(self):
        assert not _VALID_GUESS_RE.match("mot1")
        assert not _VALID_GUESS_RE.match("1mot")
        assert not _VALID_GUESS_RE.match("42")

    def test_punctuation_rejected(self):
        assert not _VALID_GUESS_RE.match("chat!")
        assert not _VALID_GUESS_RE.match("chat.")
        assert not _VALID_GUESS_RE.match("<script>")

    def test_emoji_rejected(self):
        assert not _VALID_GUESS_RE.match("😀")
        assert not _VALID_GUESS_RE.match("chat😀")

    def test_underscore_rejected(self):
        assert not _VALID_GUESS_RE.match("chat_bot")

    def test_space_rejected(self):
        assert not _VALID_GUESS_RE.match("arc en ciel")


# ---------------------------------------------------------------------------
# guess — word character validation (command integration)
# ---------------------------------------------------------------------------


class TestGuessWordValidationCommand:
    """Integration tests: invalid chars should be rejected before submit_guess."""

    async def test_digit_in_word_rejected(self):
        bot = make_bot(cooldown=0)
        bot._game_state.start_new_game("chat", Difficulty.EASY)
        ctx = make_ctx()
        ctx.author.name = "alice"
        await _guess_fn(bot, ctx, "mot1")
        message = ctx.send.call_args[0][0]
        assert "letter" in message.lower()

    async def test_special_char_in_word_rejected(self):
        bot = make_bot(cooldown=0)
        bot._game_state.start_new_game("chat", Difficulty.EASY)
        ctx = make_ctx()
        ctx.author.name = "alice"
        await _guess_fn(bot, ctx, "chat!")
        message = ctx.send.call_args[0][0]
        assert "letter" in message.lower()

    async def test_compound_word_accepted(self):
        bot = make_bot(cooldown=0)
        ctx = make_ctx()
        ctx.author.name = "alice"
        # No active game — validation passes and reaches "no game" error
        await _guess_fn(bot, ctx, "arc-en-ciel")
        message = ctx.send.call_args[0][0]
        assert "letter" not in message.lower()

    async def test_accented_word_accepted(self):
        bot = make_bot(cooldown=0)
        ctx = make_ctx()
        ctx.author.name = "alice"
        await _guess_fn(bot, ctx, "étoile")
        message = ctx.send.call_args[0][0]
        assert "letter" not in message.lower()

    async def test_help_available_to_any_user(self):
        """Any user (no mod/broadcaster role) can call help."""
        bot = make_bot()
        ctx = make_ctx()  # no special role
        await _help_fn(bot, ctx)
        ctx.send.assert_called_once()


# ---------------------------------------------------------------------------
# start command
# ---------------------------------------------------------------------------

_start_fn = StreamantixBot.start_game._callback


class TestStartPermissions:
    async def test_non_broadcaster_cannot_start(self):
        bot = make_bot()
        ctx = make_ctx()  # no special role
        await _start_fn(bot, ctx)
        ctx.send.assert_called_once()
        assert "broadcaster" in ctx.send.call_args[0][0].lower()
        assert bot._game_state.target_word is None

    async def test_moderator_cannot_start(self):
        bot = make_bot()
        ctx = make_ctx(is_mod=True)
        await _start_fn(bot, ctx)
        ctx.send.assert_called_once()
        assert "broadcaster" in ctx.send.call_args[0][0].lower()
        assert bot._game_state.target_word is None

    async def test_broadcaster_can_start(self):
        bot = make_bot()
        ctx = make_ctx(is_broadcaster=True)
        with patch("random.choice", return_value="chat"):
            await _start_fn(bot, ctx)
        ctx.send.assert_called_once()
        assert bot._game_state.target_word == "chat"


class TestStartDifficulty:
    async def test_no_difficulty_defaults_to_easy(self):
        bot = make_bot()
        ctx = make_ctx(is_broadcaster=True)
        with patch("random.choice", return_value="chat"):
            await _start_fn(bot, ctx)
        assert bot._game_state.difficulty == Difficulty.EASY

    async def test_easy_difficulty_accepted(self):
        bot = make_bot()
        ctx = make_ctx(is_broadcaster=True)
        with patch("random.choice", return_value="chat"):
            await _start_fn(bot, ctx, "easy")
        assert bot._game_state.difficulty == Difficulty.EASY

    async def test_hard_difficulty_accepted(self):
        bot = make_bot()
        ctx = make_ctx(is_broadcaster=True)
        with patch("random.choice", return_value="ambiguïté"):
            await _start_fn(bot, ctx, "hard")
        assert bot._game_state.difficulty == Difficulty.HARD

    async def test_medium_difficulty_accepted(self):
        bot = make_bot()
        ctx = make_ctx(is_broadcaster=True)
        with patch("random.choice", return_value="rêve"):
            await _start_fn(bot, ctx, "medium")
        assert bot._game_state.difficulty == Difficulty.MEDIUM

    async def test_invalid_difficulty_sends_error(self):
        bot = make_bot()
        ctx = make_ctx(is_broadcaster=True)
        await _start_fn(bot, ctx, "impossible")
        ctx.send.assert_called_once()
        assert "invalid" in ctx.send.call_args[0][0].lower()
        assert bot._game_state.target_word is None

    async def test_difficulty_is_case_insensitive(self):
        bot = make_bot()
        ctx = make_ctx(is_broadcaster=True)
        with patch("random.choice", return_value="chat"):
            await _start_fn(bot, ctx, "EASY")
        assert bot._game_state.difficulty == Difficulty.EASY


class TestStartGameState:
    async def test_start_sets_target_word(self):
        bot = make_bot()
        ctx = make_ctx(is_broadcaster=True)
        with patch("random.choice", return_value="bateau"):
            await _start_fn(bot, ctx)
        assert bot._game_state.target_word == "bateau"

    async def test_start_resets_previous_game(self):
        bot = make_bot()
        bot._game_state.start_new_game("old_word", Difficulty.EASY)
        bot._game_state.submit_guess("alice", "arbre")
        ctx = make_ctx(is_broadcaster=True)
        with patch("random.choice", return_value="chat"):
            await _start_fn(bot, ctx)
        assert bot._game_state.target_word == "chat"
        assert bot._game_state.attempt_count == 0

    async def test_start_confirmation_message_contains_difficulty(self):
        bot = make_bot()
        ctx = make_ctx(is_broadcaster=True)
        with patch("random.choice", return_value="chat"):
            await _start_fn(bot, ctx, "easy")
        message = ctx.send.call_args[0][0]
        assert "easy" in message.lower()

    async def test_start_confirmation_message_contains_prefix(self):
        bot = make_bot("!sx")
        ctx = make_ctx(is_broadcaster=True)
        with patch("random.choice", return_value="chat"):
            await _start_fn(bot, ctx)
        message = ctx.send.call_args[0][0]
        assert "!sx" in message


# ---------------------------------------------------------------------------
# OOV filtering in start_game
# ---------------------------------------------------------------------------

class _OovAwareScorer:
    """Scorer that returns None for words not in the valid set (simulates OOV)."""

    def __init__(self, valid_words: set[str]) -> None:
        self._valid = valid_words

    def score_guess(self, guess: str, target: str) -> float | None:
        from game.word_utils import clean_word
        if clean_word(guess) in self._valid:
            return 0.5
        return None

    def is_in_vocab(self, word: str) -> bool:
        from game.word_utils import clean_word
        return clean_word(word) in self._valid


@pytest.mark.asyncio
class TestStartOovFiltering:
    async def test_all_words_oov_sends_error_and_aborts(self):
        bot = make_bot()
        bot._game_state = GameState(scorer=_OovAwareScorer(set()))
        ctx = make_ctx(is_broadcaster=True)
        with patch("bot.bot.load_word_list", return_value=["chat", "licorne", "dragon"]):
            await _start_fn(bot, ctx)
        message = ctx.send.call_args[0][0]
        assert "out of vocabulary" in message.lower()
        assert bot._game_state.target_word is None

    async def test_partial_oov_starts_game_with_valid_word(self):
        bot = make_bot()
        bot._game_state = GameState(scorer=_OovAwareScorer({"chat", "dragon"}))
        ctx = make_ctx(is_broadcaster=True)
        with patch("bot.bot.load_word_list", return_value=["chat", "licorne", "dragon"]):
            await _start_fn(bot, ctx)
        assert bot._game_state.target_word in {"chat", "dragon"}

    async def test_no_scorer_skips_oov_filter(self):
        bot = make_bot()
        ctx = make_ctx(is_broadcaster=True)
        with patch("bot.bot.load_word_list", return_value=["chat", "licorne", "dragon"]):
            await _start_fn(bot, ctx)
        assert bot._game_state.target_word in {"chat", "licorne", "dragon"}


# ---------------------------------------------------------------------------
# top command (renamed from hint — shows leaderboard)
# ---------------------------------------------------------------------------

_top_fn = StreamantixBot.top._callback


class TestTopCommand:
    async def test_top_no_game_sends_error(self):
        bot = make_bot()
        ctx = make_ctx()
        await _top_fn(bot, ctx)
        message = ctx.send.call_args[0][0]
        assert "no game" in message.lower()

    async def test_top_no_guesses_sends_message(self):
        bot = make_bot()
        bot._game_state.start_new_game("chat", Difficulty.EASY)
        ctx = make_ctx()
        await _top_fn(bot, ctx)
        message = ctx.send.call_args[0][0]
        assert "no scored" in message.lower()

    async def test_top_with_guesses_shows_leaderboard(self):
        bot = make_bot(cooldown=0)
        bot._game_state = GameState(scorer=_FixedScorer())
        bot._game_state.start_new_game("chat", Difficulty.EASY)
        bot._game_state.submit_guess("alice", "chien")
        bot._game_state.submit_guess("bob", "maison")
        ctx = make_ctx()
        await _top_fn(bot, ctx)
        message = ctx.send.call_args[0][0]
        assert "1." in message
        assert "%" in message

    async def test_top_available_to_any_user(self):
        bot = make_bot()
        bot._game_state.start_new_game("chat", Difficulty.EASY)
        ctx = make_ctx()  # no special role
        await _top_fn(bot, ctx)
        ctx.send.assert_called_once()

    async def test_top_shows_at_most_ten_entries(self):
        bot = make_bot(cooldown=0)
        bot._game_state = GameState(scorer=_FixedScorer())
        bot._game_state.start_new_game("chat", Difficulty.EASY)
        for i in range(15):
            bot._game_state.submit_guess("alice", f"mot{i}")
        ctx = make_ctx()
        await _top_fn(bot, ctx)
        message = ctx.send.call_args[0][0]
        assert "11." not in message


# ---------------------------------------------------------------------------
# hint command (broadcaster — reveals next semantic hint)
# ---------------------------------------------------------------------------

_hint_fn = StreamantixBot.hint._callback


class TestHintCommand:
    async def test_hint_non_broadcaster_rejected(self):
        bot = make_bot()
        bot._game_state.start_new_game("chat", Difficulty.EASY, hint_pool=["lumiere"], hints_per_game=5)
        ctx = make_ctx(is_broadcaster=False)
        await _hint_fn(bot, ctx)
        message = ctx.send.call_args[0][0]
        assert "broadcaster" in message.lower()
        assert bot._game_state.history == []

    async def test_hint_no_game_sends_error(self):
        bot = make_bot()
        ctx = make_ctx(is_broadcaster=True)
        await _hint_fn(bot, ctx)
        message = ctx.send.call_args[0][0]
        assert "no game" in message.lower()

    async def test_hint_broadcaster_reveals_word(self):
        bot = make_bot()
        bot._game_state.start_new_game("chat", Difficulty.EASY, hint_pool=["lumiere"], hints_per_game=5)
        ctx = make_ctx(is_broadcaster=True)
        await _hint_fn(bot, ctx)
        message = ctx.send.call_args[0][0]
        assert "lumiere" in message
        assert [(entry.user, entry.raw_word) for entry in bot._game_state.history] == [
            ("viewer", "lumiere")
        ]

    async def test_hint_broadcaster_shows_counter(self):
        bot = make_bot()
        bot._game_state.start_new_game("chat", Difficulty.EASY, hint_pool=["a", "b"], hints_per_game=5)
        ctx = make_ctx(is_broadcaster=True)
        await _hint_fn(bot, ctx)
        message = ctx.send.call_args[0][0]
        assert "1/5" in message

    async def test_hint_broadcaster_limit_reached(self):
        bot = make_bot()
        bot._game_state.start_new_game("chat", Difficulty.EASY, hint_pool=["a"], hints_per_game=1)
        ctx = make_ctx(is_broadcaster=True)
        await _hint_fn(bot, ctx)   # uses the 1 allowed hint
        ctx2 = make_ctx(is_broadcaster=True)
        await _hint_fn(bot, ctx2)  # limit reached
        message = ctx2.send.call_args[0][0]
        assert "limit" in message.lower() or "reached" in message.lower()
        assert bot._game_state.attempt_count == 1

    async def test_hint_broadcaster_pool_exhausted(self):
        bot = make_bot()
        bot._game_state.start_new_game("chat", Difficulty.EASY, hint_pool=["a"], hints_per_game=5)
        ctx = make_bot()
        ctx1 = make_ctx(is_broadcaster=True)
        await _hint_fn(bot, ctx1)  # reveals "a"
        ctx2 = make_ctx(is_broadcaster=True)
        await _hint_fn(bot, ctx2)  # pool exhausted
        message = ctx2.send.call_args[0][0]
        assert "no more" in message.lower() or "pool" in message.lower()
        assert bot._game_state.attempt_count == 1


class TestHintRedemption:
    @pytest.mark.parametrize("failure", ["no_game", "limit", "exhausted"])
    async def test_failed_redemption_refunds_without_recording_guess(self, failure):
        bot = make_bot()
        if failure == "limit":
            bot._game_state.start_new_game(
                "chat", Difficulty.EASY, hint_pool=["chien"], hints_per_game=0
            )
        elif failure == "exhausted":
            bot._game_state.start_new_game("chat", Difficulty.EASY)
        channel = MagicMock()
        channel.send = AsyncMock()
        data = MagicMock()
        data.user.name = "alice"
        with patch.object(bot, "get_channel", return_value=channel), patch.object(
            bot, "_cancel_redemption", new_callable=AsyncMock
        ) as cancel, patch.object(bot, "_notify_overlay", new_callable=AsyncMock) as notify:
            await bot._handle_hint_redemption(data)

        cancel.assert_awaited_once_with(data)
        notify.assert_not_awaited()
        assert bot._game_state.history == []


# ---------------------------------------------------------------------------
# status command
# ---------------------------------------------------------------------------

_status_fn = StreamantixBot.status._callback


class TestStatusCommand:
    async def test_status_no_game_sends_error(self):
        bot = make_bot()
        ctx = make_ctx()
        await _status_fn(bot, ctx)
        message = ctx.send.call_args[0][0]
        assert "no game" in message.lower()

    async def test_status_game_in_progress_no_guesses(self):
        bot = make_bot()
        bot._game_state.start_new_game("chat", Difficulty.EASY)
        ctx = make_ctx()
        await _status_fn(bot, ctx)
        message = ctx.send.call_args[0][0]
        assert "in progress" in message.lower()
        assert "0" in message

    async def test_status_game_in_progress_with_scored_guess(self):
        bot = make_bot(cooldown=0)
        bot._game_state = GameState(scorer=_FixedScorer())
        bot._game_state.start_new_game("chat", Difficulty.EASY)
        bot._game_state.submit_guess("alice", "chien")
        ctx = make_ctx()
        await _status_fn(bot, ctx)
        message = ctx.send.call_args[0][0]
        assert "in progress" in message.lower()
        assert "%" in message

    async def test_status_game_found_shows_winner(self):
        bot = make_bot(cooldown=0)
        bot._game_state.start_new_game("chat", Difficulty.EASY)
        bot._game_state.submit_guess("alice", "chat")
        ctx = make_ctx()
        await _status_fn(bot, ctx)
        message = ctx.send.call_args[0][0]
        assert "alice" in message.lower()

    async def test_status_available_to_any_user(self):
        bot = make_bot()
        ctx = make_ctx()  # no special role
        await _status_fn(bot, ctx)
        ctx.send.assert_called_once()


# ---------------------------------------------------------------------------
# setdifficulty — validation
# ---------------------------------------------------------------------------


class TestDifficultyValidation:
    def test_easy_is_valid(self):
        assert _validate_difficulty("easy") is None

    def test_hard_is_valid(self):
        assert _validate_difficulty("hard") is None

    def test_medium_is_valid(self):
        assert _validate_difficulty("medium") is None

    def test_empty_is_invalid(self):
        assert _validate_difficulty("") is not None

    def test_none_is_invalid(self):
        assert _validate_difficulty(None) is not None

    def test_unknown_value_is_invalid(self):
        assert _validate_difficulty("impossible") is not None


# ---------------------------------------------------------------------------
# setdifficulty command
# ---------------------------------------------------------------------------

_setdifficulty_fn = StreamantixBot.setdifficulty._callback


class TestSetdifficultyPermissions:
    async def test_moderator_can_set_difficulty(self):
        bot = make_bot()
        ctx = make_ctx(is_mod=True)
        await _setdifficulty_fn(bot, ctx, "hard")
        assert bot._next_difficulty == Difficulty.HARD
        ctx.send.assert_called_once()

    async def test_broadcaster_can_set_difficulty(self):
        bot = make_bot()
        ctx = make_ctx(is_broadcaster=True)
        await _setdifficulty_fn(bot, ctx, "hard")
        assert bot._next_difficulty == Difficulty.HARD
        ctx.send.assert_called_once()

    async def test_regular_user_cannot_set_difficulty(self):
        bot = make_bot()
        ctx = make_ctx()  # no special role
        await _setdifficulty_fn(bot, ctx, "hard")
        assert bot._next_difficulty == Difficulty.EASY  # unchanged
        ctx.send.assert_called_once()
        assert "moderator" in ctx.send.call_args[0][0].lower()


class TestSetdifficultyValidation:
    async def test_invalid_difficulty_rejected(self):
        bot = make_bot()
        ctx = make_ctx(is_mod=True)
        await _setdifficulty_fn(bot, ctx, "extreme")
        assert bot._next_difficulty == Difficulty.EASY  # unchanged
        ctx.send.assert_called_once()
        assert "invalid" in ctx.send.call_args[0][0].lower()

    async def test_empty_difficulty_rejected(self):
        bot = make_bot()
        ctx = make_ctx(is_mod=True)
        await _setdifficulty_fn(bot, ctx, "")
        assert bot._next_difficulty == Difficulty.EASY  # unchanged

    async def test_valid_easy_accepted(self):
        bot = make_bot()
        ctx = make_ctx(is_mod=True)
        await _setdifficulty_fn(bot, ctx, "easy")
        assert bot._next_difficulty == Difficulty.EASY
        ctx.send.assert_called_once()

    async def test_valid_hard_accepted(self):
        bot = make_bot()
        ctx = make_ctx(is_mod=True)
        await _setdifficulty_fn(bot, ctx, "hard")
        assert bot._next_difficulty == Difficulty.HARD
        ctx.send.assert_called_once()

    async def test_valid_medium_accepted(self):
        bot = make_bot()
        ctx = make_ctx(is_mod=True)
        await _setdifficulty_fn(bot, ctx, "medium")
        assert bot._next_difficulty == Difficulty.MEDIUM
        ctx.send.assert_called_once()

    async def test_confirmation_message_contains_difficulty(self):
        bot = make_bot()
        ctx = make_ctx(is_mod=True)
        await _setdifficulty_fn(bot, ctx, "hard")
        message = ctx.send.call_args[0][0]
        assert "hard" in message.lower()

    async def test_case_insensitive(self):
        bot = make_bot()
        ctx = make_ctx(is_mod=True)
        await _setdifficulty_fn(bot, ctx, "HARD")
        assert bot._next_difficulty == Difficulty.HARD


# ---------------------------------------------------------------------------
# setdifficulty — integration with start command
# ---------------------------------------------------------------------------


class TestSetdifficultyIntegration:
    async def test_start_uses_next_difficulty_as_default(self):
        bot = make_bot()
        ctx_mod = make_ctx(is_mod=True)
        await _setdifficulty_fn(bot, ctx_mod, "hard")
        assert bot._next_difficulty == Difficulty.HARD
        ctx_broadcaster = make_ctx(is_broadcaster=True)
        with patch("random.choice", return_value="ambiguïté"):
            await _start_fn(bot, ctx_broadcaster)
        assert bot._game_state.difficulty == Difficulty.HARD

    async def test_setdifficulty_does_not_reset_current_game(self):
        bot = make_bot()
        bot._game_state.start_new_game("chat", Difficulty.EASY)
        bot._game_state.submit_guess("alice", "arbre")
        ctx = make_ctx(is_mod=True)
        await _setdifficulty_fn(bot, ctx, "hard")
        # Current game is unaffected
        assert bot._game_state.target_word == "chat"
        assert bot._game_state.attempt_count == 1


# ---------------------------------------------------------------------------
# solution command
# ---------------------------------------------------------------------------

_solution_fn = StreamantixBot.solution._callback


class TestSolutionPermissions:
    async def test_non_broadcaster_cannot_reveal(self):
        bot = make_bot()
        bot._game_state.start_new_game("secret", Difficulty.EASY)
        ctx = make_ctx()  # no special role
        await _solution_fn(bot, ctx)
        ctx.send.assert_called_once()
        assert "broadcaster" in ctx.send.call_args[0][0].lower()
        assert not bot._game_state.is_found

    async def test_moderator_cannot_reveal(self):
        bot = make_bot()
        bot._game_state.start_new_game("secret", Difficulty.EASY)
        ctx = make_ctx(is_mod=True)
        await _solution_fn(bot, ctx)
        ctx.send.assert_called_once()
        assert "broadcaster" in ctx.send.call_args[0][0].lower()
        assert not bot._game_state.is_found

    async def test_broadcaster_can_reveal(self):
        bot = make_bot()
        bot._game_state.start_new_game("secret", Difficulty.EASY)
        ctx = make_ctx(is_broadcaster=True)
        ctx.author.name = "streamer123"
        await _solution_fn(bot, ctx)
        assert bot._game_state.is_found


class TestSolutionGameState:
    async def test_reveal_requires_active_game(self):
        bot = make_bot()
        ctx = make_ctx(is_broadcaster=True)
        await _solution_fn(bot, ctx)
        ctx.send.assert_called_once()
        assert "no game" in ctx.send.call_args[0][0].lower()

    async def test_reveal_marks_game_as_found(self):
        bot = make_bot()
        bot._game_state.start_new_game("mystère", Difficulty.EASY)
        assert not bot._game_state.is_found
        ctx = make_ctx(is_broadcaster=True)
        ctx.author.name = "broadcaster"
        await _solution_fn(bot, ctx)
        assert bot._game_state.is_found

    async def test_reveal_sets_found_by_to_broadcaster(self):
        bot = make_bot()
        bot._game_state.start_new_game("énigme", Difficulty.EASY)
        ctx = make_ctx(is_broadcaster=True)
        ctx.author.name = "streamer_pro"
        await _solution_fn(bot, ctx)
        assert bot._game_state.found_by == "streamer_pro"

    async def test_reveal_message_contains_target_word(self):
        bot = make_bot()
        bot._game_state.start_new_game("papillon", Difficulty.EASY)
        ctx = make_ctx(is_broadcaster=True)
        ctx.author.name = "streamer"
        await _solution_fn(bot, ctx)
        message = ctx.send.call_args[0][0]
        assert "papillon" in message
        assert "revealed" in message.lower() or "solution" in message.lower()

    async def test_reveal_adds_to_history(self):
        bot = make_bot()
        bot._game_state.start_new_game("cascade", Difficulty.EASY)
        bot._game_state.submit_guess("alice", "rivière")
        ctx = make_ctx(is_broadcaster=True)
        ctx.author.name = "broadcaster"
        await _solution_fn(bot, ctx)
        assert bot._game_state.attempt_count == 2
        assert any(e.user == "broadcaster" for e in bot._game_state.history)


class TestSolutionOverlayNotification:
    async def test_reveal_notifies_overlay(self):
        mock_callback = AsyncMock()
        bot = make_bot()
        bot._on_state_change = mock_callback
        bot._game_state.start_new_game("solution", Difficulty.EASY)
        ctx = make_ctx(is_broadcaster=True)
        ctx.author.name = "broadcaster"
        await _solution_fn(bot, ctx)
        mock_callback.assert_called_once()
