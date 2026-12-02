// AI Model Selection increment — AC5, AC6: the selector opens, lists models
// grouped by provider, filters, marks the current selection, and reports a
// selection change; and extending the catalog requires no change to this
// component's own code.
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import ModelSelector from "./ModelSelector";

const MODELS = [
  { provider_id: "openai", model_id: "gpt-4o-mini", display_name: "GPT-4o mini", context_window: null },
  { provider_id: "openai", model_id: "gpt-4o", display_name: "GPT-4o", context_window: null },
  { provider_id: "anthropic", model_id: "claude-sonnet", display_name: "Claude Sonnet", context_window: null },
];

describe("ModelSelector", () => {
  it("shows the current selection on the closed trigger", () => {
    render(
      <ModelSelector models={MODELS} providerId="openai" modelId="gpt-4o-mini" onSelect={vi.fn()} />,
    );

    expect(screen.getByRole("button")).toHaveTextContent("Openai / GPT-4o mini");
  });

  it("applies the shared .btn convention to the trigger (AC3)", () => {
    render(
      <ModelSelector models={MODELS} providerId="openai" modelId="gpt-4o-mini" onSelect={vi.fn()} />,
    );

    expect(screen.getByRole("button")).toHaveClass("btn");
  });

  it("opens to a provider-grouped, scrollable list marking the current selection", () => {
    render(
      <ModelSelector models={MODELS} providerId="openai" modelId="gpt-4o-mini" onSelect={vi.fn()} />,
    );

    fireEvent.click(screen.getByRole("button"));

    expect(screen.getByText("OPENAI")).toBeInTheDocument();
    expect(screen.getByText("ANTHROPIC")).toBeInTheDocument();
    expect(screen.getByRole("listbox")).toBeInTheDocument();
    const selectedOption = screen.getByRole("option", { name: "GPT-4o mini" });
    expect(selectedOption).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("option", { name: "GPT-4o" })).toHaveAttribute(
      "aria-selected",
      "false",
    );
  });

  it("filters the grouped list by substring match across providers and models", () => {
    render(
      <ModelSelector models={MODELS} providerId="openai" modelId="gpt-4o-mini" onSelect={vi.fn()} />,
    );
    fireEvent.click(screen.getByRole("button"));

    fireEvent.change(screen.getByPlaceholderText("Search models..."), {
      target: { value: "claude" },
    });

    expect(screen.getByText("Claude Sonnet")).toBeInTheDocument();
    expect(screen.queryByText("GPT-4o mini")).not.toBeInTheDocument();
    expect(screen.queryByText("GPT-4o")).not.toBeInTheDocument();
  });

  it("selecting a row reports the change and closes the popover", () => {
    const onSelect = vi.fn();
    render(
      <ModelSelector models={MODELS} providerId="openai" modelId="gpt-4o-mini" onSelect={onSelect} />,
    );
    fireEvent.click(screen.getByRole("button"));

    fireEvent.click(screen.getByText("Claude Sonnet"));

    expect(onSelect).toHaveBeenCalledWith("anthropic", "claude-sonnet");
    expect(screen.queryByPlaceholderText("Search models...")).not.toBeInTheDocument();
  });

  it("renders a newly added provider/model from the catalog with no component change", () => {
    const extended = [
      ...MODELS,
      { provider_id: "google", model_id: "gemini", display_name: "Gemini", context_window: null },
    ];
    render(
      <ModelSelector models={extended} providerId="openai" modelId="gpt-4o-mini" onSelect={vi.fn()} />,
    );
    fireEvent.click(screen.getByRole("button"));

    expect(screen.getByText("GOOGLE")).toBeInTheDocument();
    expect(screen.getByText("Gemini")).toBeInTheDocument();
  });
});
