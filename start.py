from crawler_update import PostCrawler, CommentCrawler, set_risk_text_checker
import argparse


def post_run(stock_symbol, start_page, end_page, headless):
    post_crawler = PostCrawler(stock_symbol, headless=headless)
    post_crawler.crawl_post_info(start_page, end_page)


def comment_run_date(stock_symbol, start_date, end_date, headless, target_excel):
    comment_crawler = CommentCrawler(stock_symbol, headless=headless, post_excel_name=target_excel)
    comment_crawler.find_by_date(start_date, end_date)
    comment_crawler.crawl_comment_info()


def comment_run_id(stock_symbol, start_id, end_id, headless, target_excel):
    comment_crawler = CommentCrawler(stock_symbol, headless=headless, post_excel_name=target_excel)
    comment_crawler.find_by_id(start_id, end_id)
    comment_crawler.crawl_comment_info()


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Crawler CLI for posts/comments.")

    parser.add_argument(
        "--mode",
        choices=["post", "comment_date", "comment_id"],
        required=True,
        help="运行模式：post/comment_date/comment_id",
    )
    parser.add_argument("--stock", required=True, help="股票代码，例如 000001")
    parser.add_argument("--risk-text", default="示例股票名称", help="风控文本检测关键词")

    parser.add_argument(
        "--headless",
        action="store_true",
        help="启用无头模式（默认关闭）"
    )

    parser.add_argument("--start-page", type=int, help="起始页（post 模式）")
    parser.add_argument("--end-page", type=int, help="结束页（post 模式）")

    parser.add_argument("--start-date", help="起始日期 YYYY-MM-DD（comment_date 模式）")
    parser.add_argument("--end-date", help="结束日期 YYYY-MM-DD（comment_date 模式）")

    parser.add_argument("--start-id", type=int, help="起始 id（comment_id 模式）")
    parser.add_argument("--end-id", type=int, help="结束 id（comment_id 模式）")

    parser.add_argument("--target-excel", help="指定获取评论时的目标 post EXCEL 名称（如果不指定则默认使用 post_股票代码）")

    return parser


def _require(value, name: str):
    if value is None or value == "":
        raise SystemExit(f"缺少参数：--{name}")


def _print_plan(args: argparse.Namespace) -> None:
    print("========== 启动参数 ==========")
    print(f"mode: {args.mode}")
    print(f"stock: {args.stock}")
    print(f"risk_text: {args.risk_text}")
    print(f"headless: {args.headless}")

    if args.mode == "post":
        print(f"start_page: {args.start_page}")
        print(f"end_page: {args.end_page}")
    elif args.mode == "comment_date":
        print(f"start_date: {args.start_date}")
        print(f"end_date: {args.end_date}")
        print(f"target_excel: {args.target_excel if args.target_excel else '默认'}")
    elif args.mode == "comment_id":
        print(f"start_id: {args.start_id}")
        print(f"end_id: {args.end_id}")
        print(f"target_excel: {args.target_excel if args.target_excel else '默认'}")

    print("线程计划: 已关闭（单线程运行）")
    print("================================")


def run_cli(args: argparse.Namespace) -> None:
    set_risk_text_checker(args.risk_text)

    if args.mode == "post":
        _require(args.start_page, "start-page")
        _require(args.end_page, "end-page")
        _print_plan(args)
        post_run(args.stock, args.start_page, args.end_page, args.headless)

    elif args.mode == "comment_date":
        _require(args.start_date, "start-date")
        _require(args.end_date, "end-date")
        _print_plan(args)
        comment_run_date(args.stock, args.start_date, args.end_date, args.headless, args.target_excel)

    elif args.mode == "comment_id":
        _require(args.start_id, "start-id")
        _require(args.end_id, "end-id")
        _print_plan(args)
        comment_run_id(args.stock, args.start_id, args.end_id, args.headless, args.target_excel)

    print("you have fetched data successfully, congratulations!")


if __name__ == "__main__":
    parser = _build_parser()
    cli_args = parser.parse_args()
    run_cli(cli_args)