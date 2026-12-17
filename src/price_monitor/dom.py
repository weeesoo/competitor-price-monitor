"""A very small DOM on top of the standard library HTML parser.

The monitor only needs three things from a product page: find a node by class or
id, read its text, and read the JSON inside a ``<script type="application/ld+json">``.
Pulling in a browser engine for that would make the tool heavier than the job,
so this module keeps the page as a tree of tags and text nodes.
"""
from __future__ import annotations

from html.parser import HTMLParser

VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input", "link",
    "meta", "param", "source", "track", "wbr",
}
SKIP_TEXT_TAGS = {"script", "style"}


class Node:
    __slots__ = ("tag", "attrs", "children", "parent", "data")

    def __init__(self, tag: str, attrs: dict[str, str] | None = None, data: str = "") -> None:
        self.tag = tag
        self.attrs = attrs or {}
        self.children: list["Node"] = []
        self.parent: "Node | None" = None
        self.data = data

    # -- building -------------------------------------------------------
    def add(self, node: "Node") -> "Node":
        node.parent = self
        self.children.append(node)
        return node

    def add_text(self, data: str) -> None:
        if data:
            self.children.append(Node("#text", data=data))

    # -- reading --------------------------------------------------------
    def get(self, name: str, default: str = "") -> str:
        return self.attrs.get(name, default)

    @property
    def classes(self) -> set[str]:
        return set((self.attrs.get("class") or "").split())

    def text(self, skip: bool = True) -> str:
        parts: list[str] = []

        def walk(node: "Node") -> None:
            if node.tag == "#text":
                parts.append(node.data)
                return
            if skip and node.tag in SKIP_TEXT_TAGS:
                return
            for child in node.children:
                walk(child)

        walk(self)
        return " ".join(" ".join(parts).split())

    def raw_text(self) -> str:
        """Text including <script> contents, used for JSON-LD."""
        parts: list[str] = []

        def walk(node: "Node") -> None:
            if node.tag == "#text":
                parts.append(node.data)
                return
            for child in node.children:
                walk(child)

        walk(self)
        return "".join(parts)

    def find_all(self, tag: str | None = None, **attrs: str) -> list["Node"]:
        out: list["Node"] = []

        def walk(node: "Node") -> None:
            for child in node.children:
                if child.tag == "#text":
                    continue
                if self._matches(child, tag, attrs):
                    out.append(child)
                walk(child)

        walk(self)
        return out

    def find(self, tag: str | None = None, **attrs: str) -> "Node | None":
        found = self.find_all(tag, **attrs)
        return found[0] if found else None

    @staticmethod
    def _matches(node: "Node", tag: str | None, attrs: dict[str, str]) -> bool:
        if tag and node.tag != tag:
            return False
        for key, value in attrs.items():
            if key == "class":
                if value not in node.classes:
                    return False
            elif node.attrs.get(key) != value:
                return False
        return True

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<{self.tag} {self.attrs}>"


class _TreeBuilder(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("#document")
        self.stack: list[Node] = [self.root]

    def handle_starttag(self, tag: str, attrs) -> None:
        node = self.stack[-1].add(Node(tag, {k: (v or "") for k, v in attrs}))
        if tag not in VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag: str, attrs) -> None:
        self.stack[-1].add(Node(tag, {k: (v or "") for k, v in attrs}))

    def handle_endtag(self, tag: str) -> None:
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                return

    def handle_data(self, data: str) -> None:
        self.stack[-1].add_text(data)


def parse_html(html: str) -> Node:
    builder = _TreeBuilder()
    builder.feed(html)
    builder.close()
    return builder.root
