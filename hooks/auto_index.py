"""自动索引 hook：目录即分类，严格三级。

目录约定（构建时生效，不修改源文件）：

    docs/index.md                              首页（保留导语，替换 <!-- AUTO_INDEX -->）
    docs/AboutMe.md                            关于我（可选）
    docs/<板块>/<分类>/index.md                分类页（可选；有则保留导语并追加文章列表）
    docs/<板块>/<分类>/<文章>.md               文章

说明：
- 板块目录只是导航分组，不单独生成页面；空板块/空分类不显示。
- 分类页不存在时，在内存中生成「H1 分类名 + 文章列表」；不写入 docs 目录。
- 文章链接文字默认取文件名（去掉 .md），front matter 的 `title:` 可覆盖。
- 文章按 front matter 的 `order:`（数字）升序排在前，未设置 order 的按文件名排在后面。
- 已有分类 index.md 时：若有 `<!-- AUTO_ARTICLES -->` 占位，只替换为文章列表；
  否则在文末追加「## 文章」小节和列表；没有文章时不改动。
- 可选排序配置见 mkdocs.yml 的 extra.auto_index.order：它只是排序提示，不是准入清单，
  未列出的板块/分类仍会被自动发现，并排在已列出的之后（按名称排序）。
- 结构之外的 Markdown 文件不发布，打印 WARNING 并在导航/首页中忽略。
- 依赖 MkDocs 1.6.1（requirements.txt 已固定版本）的 hooks 与 File.generated 行为。
"""

from __future__ import annotations

import logging
import math
import posixpath
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote

from mkdocs.config.defaults import MkDocsConfig
from mkdocs.structure.files import File, Files, InclusionLevel
from mkdocs.utils import meta

log = logging.getLogger("mkdocs.plugins." + __name__)

HOME_URI = "index.md"
ABOUT_URI = "AboutMe.md"

HOME_MARKER = "<!-- AUTO_INDEX -->"
ARTICLES_MARKER = "<!-- AUTO_ARTICLES -->"

CATEGORY_INDEX_LABEL = "概览"
HOME_LABEL = "首页"
ABOUT_LABEL = "AboutMe"

# 最近一次 on_files 的统计：(板块数, 分类数, 文章数)
_last_stats: tuple[int, int, int] | None = None


@dataclass
class Article:
    src_uri: str
    filename: str
    title: str
    order: float | None


@dataclass
class Category:
    name: str
    articles: list[Article] = field(default_factory=list)


@dataclass
class Sector:
    name: str
    categories: list[Category] = field(default_factory=list)


def _is_allowed_page(src_uri: str) -> bool:
    """只允许根级 index.md / AboutMe.md 以及两级目录下的 .md 文件。"""
    if src_uri in (HOME_URI, ABOUT_URI):
        return True
    parts = src_uri.split("/")
    return (
        len(parts) == 3
        and bool(parts[0])
        and bool(parts[1])
        and parts[2].lower().endswith(".md")
    )


def _exclude_stray_pages(files: Files) -> None:
    """结构之外的 Markdown 不发布，并给出警告（不删除磁盘上的文件）。"""
    for file in list(files):
        if not file.is_documentation_page() or _is_allowed_page(file.src_uri):
            continue
        log.warning(
            "auto_index: 忽略结构外的 Markdown 文件 %s"
            "（只发布 %s、%s 与 <板块>/<分类>/*.md）",
            file.src_uri,
            HOME_URI,
            ABOUT_URI,
        )
        file.inclusion = InclusionLevel.EXCLUDED


def _read_order_config(config: MkDocsConfig) -> tuple[list[str], dict[str, list[str]]]:
    """读取 extra.auto_index.order 的可选排序提示。格式：板块名 -> 分类名列表。"""
    extra = config.get("extra")
    # MkDocs 的 extra 是 LegacyConfig（Mapping 但不是 dict），不能只用 isinstance(..., dict)
    if not isinstance(extra, Mapping):
        return [], {}
    auto = extra.get("auto_index")
    if auto is None:
        return [], {}
    if not isinstance(auto, Mapping):
        log.warning("auto_index: extra.auto_index 应为映射，已忽略排序配置")
        return [], {}
    order = auto.get("order")
    if order is None:
        return [], {}
    if not isinstance(order, Mapping):
        log.warning(
            "auto_index: extra.auto_index.order 应为「板块名 -> 分类列表」映射，已忽略排序配置"
        )
        return [], {}

    sector_order: list[str] = []
    category_order: dict[str, list[str]] = {}
    for raw_sector, raw_categories in order.items():
        sector = str(raw_sector)
        sector_order.append(sector)
        if raw_categories is None:
            category_order[sector] = []
        elif isinstance(raw_categories, (list, tuple)):
            category_order[sector] = [
                str(item) for item in raw_categories if item is not None
            ]
        else:
            log.warning(
                "auto_index: extra.auto_index.order 中板块「%s」的值应为分类列表，已忽略其分类排序",
                sector,
            )
            category_order[sector] = []
    return sector_order, category_order


def _sort_by_preference(available: Iterable[str], preferred: list[str]) -> list[str]:
    """已列出的按配置顺序在前，未列出的按名称排在后面；忽略配置中不存在的名字。"""
    available_set = set(available)
    preferred_set = set(preferred)
    ordered = [name for name in dict.fromkeys(preferred) if name in available_set]
    ordered.extend(sorted(available_set - preferred_set))
    return ordered


def _read_article_meta(file: File) -> tuple[str, float | None]:
    """返回 (链接文字, 排序值)。默认标题为去扩展名的文件名；order 非数字时警告并忽略。"""
    filename = posixpath.basename(file.src_uri)
    default_title = posixpath.splitext(filename)[0]
    try:
        _, data = meta.get_data(file.content_string)
    except OSError as exc:  # 读取失败时 MkDocs 之后也会报错，这里只回退默认值
        log.warning("auto_index: 无法读取 %s 的 front matter：%s", file.src_uri, exc)
        return default_title, None

    raw_title = data.get("title")
    if raw_title is None:
        title = default_title
    else:
        title = " ".join(str(raw_title).split())
        if not title:
            title = default_title

    order: float | None = None
    raw_order = data.get("order")
    if raw_order is not None:
        if isinstance(raw_order, bool):
            log.warning("auto_index: %s 的 order=%r 不是数字，已忽略", file.src_uri, raw_order)
        else:
            try:
                order = float(raw_order)
                if not math.isfinite(order):
                    raise ValueError
            except (TypeError, ValueError):
                log.warning(
                    "auto_index: %s 的 order=%r 不是数字，已忽略",
                    file.src_uri,
                    raw_order,
                )
                order = None
    return title, order


def _article_sort_key(article: Article) -> tuple[int, float, str]:
    if article.order is None:
        return (1, 0.0, article.filename)
    return (0, article.order, article.filename)


def _discover_sectors(
    files: Files,
    sector_order: list[str],
    category_order: dict[str, list[str]],
) -> list[Sector]:
    """扫描文档集合中的 <板块>/<分类>/*.md，按配置提示和名称排序。"""
    grouped: dict[str, dict[str, list[Article]]] = {}
    for file in files:
        if not file.is_documentation_page() or file.inclusion.is_excluded():
            continue
        parts = file.src_uri.split("/")
        if len(parts) != 3 or not parts[2].lower().endswith(".md"):
            continue
        sector, category, filename = parts
        # 分类存在即可（哪怕只有 index.md、暂无文章）；空目录没有任何文件，不会出现
        article_list = grouped.setdefault(sector, {}).setdefault(category, [])
        if filename == "index.md":
            continue
        title, order = _read_article_meta(file)
        article_list.append(
            Article(
                src_uri=file.src_uri,
                filename=filename,
                title=title,
                order=order,
            )
        )

    sectors: list[Sector] = []
    for sector_name in _sort_by_preference(grouped.keys(), sector_order):
        categories: list[Category] = []
        sector_categories = grouped[sector_name]
        for category_name in _sort_by_preference(
            sector_categories.keys(), category_order.get(sector_name, [])
        ):
            articles = sorted(sector_categories[category_name], key=_article_sort_key)
            categories.append(Category(name=category_name, articles=articles))
        sectors.append(Sector(name=sector_name, categories=categories))
    return sectors


def _md_link(text: str, target: str) -> str:
    """生成 Markdown 相对链接；文本转义方括号，路径做 URL 编码（MkDocs 会解码并校验目标）。"""
    safe_text = text.replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")
    return f"[{safe_text}]({quote(target, safe='/')})"


def _article_list(articles: list[Article]) -> str:
    return "\n".join(f"- {_md_link(article.title, article.filename)}" for article in articles)


def _home_block(sectors: list[Sector]) -> str:
    """首页 <!-- AUTO_INDEX --> 的替换内容：按板块分组的分类目录（带文章数）。"""
    if not sectors:
        return "_暂无文章。_\n"
    blocks: list[str] = []
    for sector in sectors:
        lines = [f"## {sector.name}", ""]
        for category in sector.categories:
            target = f"{sector.name}/{category.name}/index.md"
            lines.append(
                f"- {_md_link(category.name, target)}（{len(category.articles)} 篇）"
            )
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) + "\n"


def _update_home(files: Files, config: MkDocsConfig, sectors: list[Sector]) -> None:
    """替换首页的 AUTO_INDEX 占位；若首页文件不存在则生成一个最小首页。"""
    block = _home_block(sectors)
    home = files.get_file_from_path(HOME_URI)
    if home is None:
        files.append(
            File.generated(
                config,
                HOME_URI,
                content=f"# {HOME_LABEL}\n\n{block}",
                inclusion=InclusionLevel.INCLUDED,
            )
        )
        return

    original = home.content_string
    if HOME_MARKER in original:
        content = original.replace(HOME_MARKER, block)
    else:
        log.warning(
            "auto_index: %s 中没有找到 %s 占位符，已在文末追加自动目录",
            HOME_URI,
            HOME_MARKER,
        )
        content = original.rstrip() + "\n\n" + block
    if content != original:
        # 只改内存中的内容，不回写源文件
        home.content_string = content


def _category_page_content(category: Category) -> str:
    """生成没有手写 index.md 的分类页：H1 分类名 + 自动文章列表。"""
    return f"# {category.name}\n\n{_article_list(category.articles)}\n"


def _append_articles_to_index(content: str, category: Category) -> str:
    """已有手写 index.md：保留导语，替换 AUTO_ARTICLES 占位或追加「## 文章」小节。"""
    listing = _article_list(category.articles)
    if ARTICLES_MARKER in content:
        replacement = listing if listing else "暂无文章。"
        return content.replace(ARTICLES_MARKER, replacement)
    if not listing:
        return content
    return content.rstrip() + "\n\n## 文章\n\n" + listing + "\n"


def _ensure_category_pages(files: Files, config: MkDocsConfig, sectors: list[Sector]) -> None:
    """更新已有分类 index.md，或为没有 index.md 的分类生成内存页面。"""
    for sector in sectors:
        for category in sector.categories:
            index_uri = f"{sector.name}/{category.name}/index.md"
            existing = files.get_file_from_path(index_uri)
            if existing is not None and not existing.inclusion.is_excluded():
                original = existing.content_string
                content = _append_articles_to_index(original, category)
                if content != original:
                    existing.content_string = content
                continue

            # 没有手写 index.md（或它被 exclude_docs 排除）：生成内存页面，不写入 docs 目录
            if existing is not None:
                files.remove(existing)
            files.append(
                File.generated(
                    config,
                    index_uri,
                    content=_category_page_content(category),
                    inclusion=InclusionLevel.INCLUDED,
                )
            )


def _build_nav(files: Files, sectors: list[Sector]) -> list[Any]:
    """生成 MkDocs nav：首页、AboutMe、各板块 -> 各分类（概览 + 文章）。"""
    nav: list[Any] = [{HOME_LABEL: HOME_URI}]
    about = files.get_file_from_path(ABOUT_URI)
    if about is not None and not about.inclusion.is_excluded():
        nav.append({ABOUT_LABEL: ABOUT_URI})

    for sector in sectors:
        sector_children: list[Any] = []
        for category in sector.categories:
            index_uri = f"{sector.name}/{category.name}/index.md"
            category_children: list[Any] = [{CATEGORY_INDEX_LABEL: index_uri}]
            for article in category.articles:
                # 显式指定导航文字，保证默认取文件名（去 .md），与自动列表一致
                category_children.append({article.title: article.src_uri})
            sector_children.append({category.name: category_children})
        nav.append({sector.name: sector_children})
    return nav


def on_files(files: Files, *, config: MkDocsConfig) -> Files:
    global _last_stats

    _exclude_stray_pages(files)
    sector_order, category_order = _read_order_config(config)
    sectors = _discover_sectors(files, sector_order, category_order)
    _update_home(files, config, sectors)
    _ensure_category_pages(files, config, sectors)
    config["nav"] = _build_nav(files, sectors)

    category_count = sum(len(sector.categories) for sector in sectors)
    article_count = sum(
        len(category.articles)
        for sector in sectors
        for category in sector.categories
    )
    _last_stats = (len(sectors), category_count, article_count)
    return files


def on_post_build(*, config: MkDocsConfig) -> None:
    if _last_stats is None:
        return
    sector_count, category_count, article_count = _last_stats
    log.info(
        "auto_index: %d 个板块 / %d 个分类 / %d 篇文章",
        sector_count,
        category_count,
        article_count,
    )
