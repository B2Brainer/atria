// Acceptance criteria 1-5, 13, 14, 15: Settings visual rework, three-state
// credential status, and credential round trips in the UI.
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { atria } from "../api";
import Settings from "./Settings";

vi.mock("../api", () => ({
  atria: {
    getCredentialStatus: vi.fn(),
    setCredential: vi.fn(),
    removeCredential: vi.fn(),
  },
}));

afterEach(() => {
  vi.clearAllMocks();
});

describe("Settings", () => {
  it("shows 'Connected' when a provider's credential is configured and not known invalid", async () => {
    vi.mocked(atria.getCredentialStatus).mockResolvedValue({
      configured: true,
      status: "configured",
      masked_preview: "test-***1234",
    });

    render(<Settings onBackToChat={() => {}} />);

    expect(await screen.findAllByText("Connected")).toHaveLength(4);
  });

  it("shows 'Key invalid' and the rejection message when a provider's stored credential failed validation", async () => {
    vi.mocked(atria.getCredentialStatus).mockResolvedValue({
      configured: true,
      status: "invalid",
      masked_preview: "test-***1234",
    });

    render(<Settings onBackToChat={() => {}} />);

    expect(await screen.findAllByText("Key invalid")).toHaveLength(4);
    expect(
      screen.getAllByText("The provider rejected this key. Replace it to keep using Anthropic models."),
    ).toHaveLength(1);
  });

  it("shows 'Not configured' and a Save-key form when no credential is stored", async () => {
    vi.mocked(atria.getCredentialStatus).mockResolvedValue({
      configured: false,
      status: "not_configured",
      masked_preview: null,
    });

    render(<Settings onBackToChat={() => {}} />);

    expect(await screen.findAllByText("Not configured")).toHaveLength(4);
    expect(screen.getAllByText("Save key")).toHaveLength(4);
  });

  it("a 'configured' card renders no error line and no red-bordered input (AC5 absence check)", async () => {
    vi.mocked(atria.getCredentialStatus).mockResolvedValue({
      configured: true,
      status: "configured",
      masked_preview: "test-***1234",
    });

    render(<Settings onBackToChat={() => {}} />);
    await screen.findAllByText("Connected");

    expect(
      screen.queryByText(/The provider rejected this key/),
    ).not.toBeInTheDocument();
    expect(document.querySelector("input.invalid")).not.toBeInTheDocument();
  });

  it("a 'not_configured' card renders no error line and no red-bordered input (AC5 absence check)", async () => {
    vi.mocked(atria.getCredentialStatus).mockResolvedValue({
      configured: false,
      status: "not_configured",
      masked_preview: null,
    });

    render(<Settings onBackToChat={() => {}} />);
    await screen.findAllByText("Not configured");

    expect(
      screen.queryByText(/The provider rejected this key/),
    ).not.toBeInTheDocument();
    expect(document.querySelector("input.invalid")).not.toBeInTheDocument();
  });

  it("submitting a credential calls setCredential and never displays the secret back", async () => {
    vi.mocked(atria.getCredentialStatus).mockResolvedValue({
      configured: false,
      status: "not_configured",
      masked_preview: null,
    });
    vi.mocked(atria.setCredential).mockResolvedValue({ success: true });

    render(<Settings onBackToChat={() => {}} />);
    await screen.findAllByText("Not configured");

    const [input] = screen.getAllByPlaceholderText("Paste API key");
    fireEvent.change(input, { target: { value: "test-super-secret" } });
    const [saveButton] = screen.getAllByText("Save key");
    fireEvent.click(saveButton);

    await waitFor(() =>
      expect(atria.setCredential).toHaveBeenCalledWith("anthropic", "test-super-secret"),
    );
    expect(screen.queryByDisplayValue("test-super-secret")).not.toBeInTheDocument();
  });

  it("Replace reveals a Save-key form without removing the existing credential first", async () => {
    vi.mocked(atria.getCredentialStatus).mockResolvedValue({
      configured: true,
      status: "configured",
      masked_preview: "test-***1234",
    });
    vi.mocked(atria.setCredential).mockResolvedValue({ success: true });

    render(<Settings onBackToChat={() => {}} />);
    const [replaceButton] = await screen.findAllByText("Replace");
    fireEvent.click(replaceButton);

    const [input] = screen.getAllByPlaceholderText("Paste API key");
    fireEvent.change(input, { target: { value: "test-new-secret" } });
    const [saveButton] = screen.getAllByText("Save key");
    fireEvent.click(saveButton);

    await waitFor(() =>
      expect(atria.setCredential).toHaveBeenCalledWith("anthropic", "test-new-secret"),
    );
    expect(atria.removeCredential).not.toHaveBeenCalled();
  });

  it("a failed setCredential call surfaces an error banner instead of an unhandled rejection", async () => {
    vi.mocked(atria.getCredentialStatus).mockResolvedValue({
      configured: false,
      status: "not_configured",
      masked_preview: null,
    });
    vi.mocked(atria.setCredential).mockRejectedValue(new Error("credential operation failed"));

    render(<Settings onBackToChat={() => {}} />);
    await screen.findAllByText("Not configured");

    const [input] = screen.getAllByPlaceholderText("Paste API key");
    fireEvent.change(input, { target: { value: "test-secret" } });
    const [saveButton] = screen.getAllByText("Save key");
    fireEvent.click(saveButton);

    expect(await screen.findByText("credential operation failed")).toBeInTheDocument();
  });

  it("the API key input is masked (type=password), not plain text", async () => {
    vi.mocked(atria.getCredentialStatus).mockResolvedValue({
      configured: false,
      status: "not_configured",
      masked_preview: null,
    });

    render(<Settings onBackToChat={() => {}} />);
    const [input] = await screen.findAllByPlaceholderText("Paste API key");

    expect(input).toHaveAttribute("type", "password");
  });

  it("removing a credential calls removeCredential", async () => {
    vi.mocked(atria.getCredentialStatus).mockResolvedValue({
      configured: true,
      status: "configured",
      masked_preview: "test-***1234",
    });
    vi.mocked(atria.removeCredential).mockResolvedValue({ success: true });

    render(<Settings onBackToChat={() => {}} />);
    const [removeButton] = await screen.findAllByText("Remove");
    fireEvent.click(removeButton);

    await waitFor(() => expect(atria.removeCredential).toHaveBeenCalledWith("anthropic"));
  });

  it("renders each provider card with its proper-cased name and the shared .card convention", async () => {
    vi.mocked(atria.getCredentialStatus).mockResolvedValue({
      configured: false,
      status: "not_configured",
      masked_preview: null,
    });

    render(<Settings onBackToChat={() => {}} />);

    for (const label of ["Anthropic", "OpenAI", "Google", "Perplexity"]) {
      const el = await screen.findByText(label);
      expect(el.closest(".card")).toBeInTheDocument();
    }
  });

  it("renders no Preferences UI", async () => {
    vi.mocked(atria.getCredentialStatus).mockResolvedValue({
      configured: false,
      status: "not_configured",
      masked_preview: null,
    });

    render(<Settings onBackToChat={() => {}} />);
    await screen.findAllByText("Not configured");

    expect(screen.queryByText("Preferences")).not.toBeInTheDocument();
    expect(screen.queryByRole("switch")).not.toBeInTheDocument();
  });

  it("a Perplexity credential can be saved through the same generic card flow", async () => {
    vi.mocked(atria.getCredentialStatus).mockResolvedValue({
      configured: false,
      status: "not_configured",
      masked_preview: null,
    });
    vi.mocked(atria.setCredential).mockResolvedValue({ success: true });

    render(<Settings onBackToChat={() => {}} />);
    await screen.findAllByText("Not configured");

    expect(screen.getByText("Perplexity")).toBeInTheDocument();
    const inputs = screen.getAllByPlaceholderText("Paste API key");
    const saveButtons = screen.getAllByText("Save key");
    const perplexityIndex = 3; // PROVIDERS = ["anthropic", "openai", "google", "perplexity"]

    fireEvent.change(inputs[perplexityIndex], { target: { value: "pplx-secret" } });
    fireEvent.click(saveButtons[perplexityIndex]);

    await waitFor(() =>
      expect(atria.setCredential).toHaveBeenCalledWith("perplexity", "pplx-secret"),
    );
  });

  it("renders the Atria logo (not a 'Back to chat' control) and returns to chat on click", async () => {
    vi.mocked(atria.getCredentialStatus).mockResolvedValue({
      configured: false,
      status: "not_configured",
      masked_preview: null,
    });
    const onBackToChat = vi.fn();

    render(<Settings onBackToChat={onBackToChat} />);
    await screen.findAllByText("Not configured");

    expect(screen.queryByText("Back to chat")).not.toBeInTheDocument();
    fireEvent.click(screen.getByText("Atria"));

    expect(onBackToChat).toHaveBeenCalledTimes(1);
  });

  it("renders the SETTINGS heading and the active Providers nav item", async () => {
    vi.mocked(atria.getCredentialStatus).mockResolvedValue({
      configured: false,
      status: "not_configured",
      masked_preview: null,
    });

    render(<Settings onBackToChat={() => {}} />);
    await screen.findAllByText("Not configured");

    expect(screen.getByText("SETTINGS")).toBeInTheDocument();
    expect(screen.getByText("Providers")).toHaveClass("active");
  });
});
