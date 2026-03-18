"""CLI 명령어 테스트"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.cli import cmd_modes, cmd_stats, parse_args


class TestParseArgs:
    def test_modes_command(self):
        with patch("sys.argv", ["cli", "modes"]):
            args = parse_args()
            assert args.command == "modes"

    def test_crawl_command(self):
        with patch("sys.argv", ["cli", "crawl", "-k", "맥북", "-m", "used_goods"]):
            args = parse_args()
            assert args.command == "crawl"
            assert args.keyword == "맥북"
            assert args.mode == "used_goods"

    def test_crawl_with_platform(self):
        with patch("sys.argv", ["cli", "crawl", "-k", "맥북", "-p", "danggeun"]):
            args = parse_args()
            assert args.platform == "danggeun"

    def test_analyze_command(self):
        with patch(
            "sys.argv",
            ["cli", "analyze", "-t", "맥북 프로", "--price", "1500000"],
        ):
            args = parse_args()
            assert args.command == "analyze"
            assert args.title == "맥북 프로"
            assert args.price == 1500000

    def test_analyze_skip_ai(self):
        with patch(
            "sys.argv",
            ["cli", "analyze", "-t", "test", "--price", "100", "--skip-ai"],
        ):
            args = parse_args()
            assert args.skip_ai is True

    def test_stats_command(self):
        with patch("sys.argv", ["cli", "stats", "--top", "5"]):
            args = parse_args()
            assert args.command == "stats"
            assert args.top == 5

    def test_pipeline_command(self):
        with patch("sys.argv", ["cli", "pipeline", "-m", "job_posting"]):
            args = parse_args()
            assert args.command == "pipeline"
            assert args.mode == "job_posting"

    def test_dashboard_command(self):
        with patch("sys.argv", ["cli", "dashboard", "--port", "9000"]):
            args = parse_args()
            assert args.command == "dashboard"
            assert args.port == 9000

    def test_no_command(self):
        with patch("sys.argv", ["cli"]):
            args = parse_args()
            assert args.command is None


class TestCmdModes:
    @pytest.mark.asyncio
    async def test_lists_all_modes(self, capsys):
        args = MagicMock()
        await cmd_modes(args)
        output = capsys.readouterr().out
        assert "used_goods" in output
        assert "job_posting" in output
        assert "price_tracker" in output


class TestCmdStats:
    @pytest.mark.asyncio
    async def test_shows_stats(self, capsys, tmp_path):
        with patch("src.storage.repository.Repository") as MockRepo:
            repo = AsyncMock()
            repo.get_listing_stats = AsyncMock(return_value={
                "total_listings": 100,
                "scored_listings": 50,
                "notified_listings": 10,
                "avg_deal_score": 75.5,
            })
            repo.get_top_deals = AsyncMock(return_value=[])
            repo.init_db = AsyncMock()
            repo.close = AsyncMock()
            MockRepo.return_value = repo

            args = MagicMock()
            args.top = 0
            await cmd_stats(args)

            output = capsys.readouterr().out
            assert "100" in output
            assert "50" in output
            assert "10" in output

    @pytest.mark.asyncio
    async def test_stats_with_top(self, capsys):
        with patch("src.storage.repository.Repository") as MockRepo:
            mock_deal = MagicMock()
            mock_deal.deal_score = 90
            mock_deal.title = "맥북 프로 M3"
            mock_deal.price = 1500000
            mock_deal.discount_rate = 0.25

            repo = AsyncMock()
            repo.get_listing_stats = AsyncMock(return_value={
                "total_listings": 1,
                "scored_listings": 1,
                "notified_listings": 1,
                "avg_deal_score": 90,
            })
            repo.get_top_deals = AsyncMock(return_value=[mock_deal])
            repo.init_db = AsyncMock()
            repo.close = AsyncMock()
            MockRepo.return_value = repo

            args = MagicMock()
            args.top = 5
            await cmd_stats(args)

            output = capsys.readouterr().out
            assert "TOP 5" in output
            assert "90점" in output


class TestMainErrorHandling:
    def test_graceful_bot_error(self):
        """BotError 발생 시 깨끗한 에러 메시지 출력"""
        from src.cli import main
        from src.exceptions import ConfigurationError

        with (
            patch("sys.argv", ["cli", "pipeline"]),
            patch(
                "src.cli.asyncio.run",
                side_effect=ConfigurationError("GEMINI_API_KEY 누락"),
            ),
            pytest.raises(SystemExit) as exc_info,
        ):
            main()

        assert exc_info.value.code == 1

    def test_keyboard_interrupt(self, capsys):
        """Ctrl+C 시 깨끗한 종료"""
        from src.cli import main

        with (
            patch("sys.argv", ["cli", "pipeline"]),
            patch("src.cli.asyncio.run", side_effect=KeyboardInterrupt),
        ):
            main()  # should not raise

        output = capsys.readouterr().out
        assert "중단" in output
