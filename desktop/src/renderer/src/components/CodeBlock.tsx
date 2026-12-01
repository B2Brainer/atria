import { useEffect, useRef, useState } from "react";
import type { ComponentProps, ReactNode } from "react";

function extractText(node: ReactNode): string {
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(extractText).join("");
  if (node && typeof node === "object" && "props" in node) {
    return extractText((node as { props: { children?: ReactNode } }).props.children);
  }
  return "";
}

// react-markdown passes a `node` (hast) prop to custom component renderers
// that is not a valid DOM attribute — destructured out so it is never
// spread onto the <pre> element.
type Props = ComponentProps<"pre"> & { node?: unknown };

export function CodeBlock({ children, node, ...rest }: Props) {
  void node;
  const [copied, setCopied] = useState(false);
  const codeText = extractText(children);
  const resetTimeout = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => () => clearTimeout(resetTimeout.current ?? undefined), []);

  const handleCopy = () => {
    navigator.clipboard
      .writeText(codeText)
      .then(() => {
        setCopied(true);
        clearTimeout(resetTimeout.current ?? undefined);
        resetTimeout.current = setTimeout(() => setCopied(false), 1500);
      })
      .catch(() => {
        // Clipboard access can be denied/unavailable; the button simply
        // stays in its "Copy" state so the user can retry.
      });
  };

  return (
    <div className="code-block">
      <button type="button" className="code-block-copy" onClick={handleCopy}>
        {copied ? "Copied" : "Copy"}
      </button>
      <pre {...rest}>{children}</pre>
    </div>
  );
}
