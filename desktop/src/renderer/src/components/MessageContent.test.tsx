// Increment F Acceptance Criteria 1, 2, 4, 5, 6, 9.
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import MessageContent from "./MessageContent";

afterEach(() => {
  vi.clearAllMocks();
});

describe("MessageContent", () => {
  it("renders Markdown constructs as formatted elements (AC1)", () => {
    const content = [
      "# Heading",
      "",
      "Some **bold** and *italic* text.",
      "",
      "- one",
      "- two",
      "",
      "| A | B |",
      "| - | - |",
      "| 1 | 2 |",
      "",
      "[a link](https://example.com)",
      "",
      "> a quote",
      "",
      "```",
      "plain code",
      "```",
    ].join("\n");

    render(<MessageContent content={content} />);

    expect(screen.getByRole("heading", { level: 1, name: "Heading" })).toBeInTheDocument();
    expect(screen.getByText("bold").tagName).toBe("STRONG");
    expect(screen.getByText("italic").tagName).toBe("EM");
    expect(screen.getByRole("list")).toBeInTheDocument();
    expect(screen.getByRole("table")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "a link" })).toHaveAttribute(
      "href",
      "https://example.com",
    );
    expect(screen.getByText("a quote").closest("blockquote")).toBeInTheDocument();
    expect(screen.getByText("plain code")).toBeInTheDocument();
  });

  it("applies syntax highlighting for a declared language and falls back for unrecognized ones (AC2)", () => {
    const content = ["```python", "def f(): pass", "```", "", "```not-a-lang", "x = 1", "```"].join(
      "\n",
    );

    const { container } = render(<MessageContent content={content} />);

    const highlighted = container.querySelector("code.language-python");
    expect(highlighted).not.toBeNull();
    expect(highlighted!.querySelector("span[class^='hljs-']")).not.toBeNull();

    expect(screen.getByText("x = 1")).toBeInTheDocument();
  });

  it("copies the code block's original text, not highlighted markup, to the clipboard (AC3)", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });

    render(<MessageContent content={["```python", "def f(): pass", "```"].join("\n")} />);

    fireEvent.click(screen.getByRole("button", { name: "Copy" }));

    expect(writeText).toHaveBeenCalledWith("def f(): pass\n");
  });

  it("renders inline and block math as KaTeX output, not raw LaTeX source (AC4)", () => {
    const content = "Inline $x^2$ and block:\n\n$$y = mx + b$$";

    const { container } = render(<MessageContent content={content} />);

    expect(container.querySelectorAll(".katex").length).toBeGreaterThan(0);
    expect(screen.queryByText(/\$x\^2\$/)).not.toBeInTheDocument();
    expect(screen.queryByText(/\$\$y = mx \+ b\$\$/)).not.toBeInTheDocument();
  });

  it("wraps rendered content in the content-width/typography container and leaves plain text unaffected (AC5)", () => {
    const { container } = render(<MessageContent content="just a plain sentence" />);

    expect(container.querySelector(".message-content")).not.toBeNull();
    expect(screen.getByText("just a plain sentence")).toBeInTheDocument();
  });

  it("does not render HTML-like content as live DOM elements (AC6)", () => {
    const content = '<img src=x onerror="window.__pwned = true">\n\n<script>window.__pwned = true</script>';

    const { container } = render(<MessageContent content={content} />);

    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("script")).toBeNull();
    expect((window as unknown as { __pwned?: boolean }).__pwned).toBeUndefined();
  });

  it("does not throw and preserves surrounding structure for degenerate input (AC9)", () => {
    for (const content of ["", "   ", "```\nunclosed code block"]) {
      const { container, unmount } = render(
        <div className="assistant-response">
          <MessageContent content={content} />
        </div>,
      );
      expect(container.querySelector(".assistant-response")).not.toBeNull();
      unmount();
    }
  });
});
