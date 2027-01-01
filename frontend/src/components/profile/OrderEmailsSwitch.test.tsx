import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { getMyProfile, updateMyProfile } from "@/lib/api";
import { renderWithProviders } from "@/test-utils";
import type { UserProfile } from "@/types/auth";
import { OrderEmailsSwitch } from "./OrderEmailsSwitch";

vi.mock("@/lib/api", () => ({ getMyProfile: vi.fn(), updateMyProfile: vi.fn() }));

const PROFILE: UserProfile = {
  first_name: "Ana",
  last_name: null,
  birthdate: null,
  phone: null,
  onboarding_complete: true,
  order_status_emails: true,
};
const LABEL = { name: "Avisarme por email los cambios de mis pedidos" };

beforeEach(() => {
  vi.mocked(getMyProfile).mockReset();
  vi.mocked(updateMyProfile).mockReset();
});

describe("OrderEmailsSwitch", () => {
  it("is on by default when the profile does not say", async () => {
    const { order_status_emails: _omit, ...older } = PROFILE;
    vi.mocked(getMyProfile).mockResolvedValue(older);
    renderWithProviders(<OrderEmailsSwitch />);

    expect(await screen.findByRole("checkbox", LABEL)).toBeChecked();
    expect(
      screen.getByText("Te avisamos cuando lo confirmamos, cuando está listo y cuando lo entregamos."),
    ).toBeInTheDocument();
  });

  it("saves the change", async () => {
    vi.mocked(getMyProfile).mockResolvedValue(PROFILE);
    vi.mocked(updateMyProfile).mockResolvedValue({ ...PROFILE, order_status_emails: false });
    const user = userEvent.setup();
    renderWithProviders(<OrderEmailsSwitch />);

    await user.click(await screen.findByRole("checkbox", LABEL));

    await waitFor(() => expect(updateMyProfile).toHaveBeenCalledWith({ order_status_emails: false }));
    expect(screen.getByRole("checkbox", LABEL)).not.toBeChecked();
  });

  it("puts the switch back and says so when saving fails", async () => {
    vi.mocked(getMyProfile).mockResolvedValue(PROFILE);
    vi.mocked(updateMyProfile).mockImplementation(async () => {
      throw new Error("offline");
    });
    const user = userEvent.setup();
    renderWithProviders(<OrderEmailsSwitch />);

    await user.click(await screen.findByRole("checkbox", LABEL));

    expect(await screen.findByText("No pudimos guardar el cambio. Probá de nuevo.")).toBeInTheDocument();
    // What the customer sees: jsdom leaves the hidden input's `checked` behind
    // after a controlled revert, the control's state is the source of truth.
    const control = document.querySelector('[data-part="control"]');
    await waitFor(() => expect(control).toHaveAttribute("data-state", "checked"));
  });

  it("has no axe violations", async () => {
    vi.mocked(getMyProfile).mockResolvedValue(PROFILE);
    const { container } = renderWithProviders(<OrderEmailsSwitch />);
    await screen.findByRole("checkbox", LABEL);

    const results = await axe(container);
    expect(results.violations).toHaveLength(0);
  });
});
