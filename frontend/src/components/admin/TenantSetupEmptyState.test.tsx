import { screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderWithProviders } from "@/test-utils";
import { ApiError } from "@/lib/api";
import { TenantSetupEmptyState } from "./TenantSetupEmptyState";

const h = vi.hoisted(() => ({
  getTenant: vi.fn(),
}));

vi.mock("@/lib/api", async (importActual) => {
  const actual = await importActual<typeof import("@/lib/api")>();
  return {
    ...actual,
    getTenant: h.getTenant,
  };
});

vi.mock("@/router/navigation", () => ({
  Link: ({
    href,
    children,
    ...rest
  }: {
    href: string;
    children: React.ReactNode;
  }) => (
    <a href={href} {...rest}>
      {children}
    </a>
  ),
}));

function existingTenant() {
  return Promise.resolve({
    tenant: {
      id: "t1",
      user_id: "u1",
      name: "Repostería La Flor",
      currency: "ARS",
      city: null,
    },
  });
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe("TenantSetupEmptyState", () => {
  it("with no tenant (404): shows the empty state with a CTA to /onboarding/tenant", async () => {
    h.getTenant.mockRejectedValue(new ApiError(404, "Tenant not found"));
    renderWithProviders(<TenantSetupEmptyState />);

    const cta = await screen.findByRole("link", {
      name: "Configurar mi negocio",
    });
    expect(cta).toHaveAttribute("href", "/onboarding/tenant");
    expect(
      screen.getByText(/Todavía no registraste tu negocio/),
    ).toBeInTheDocument();
  });

  it("with a tenant (200): renders nothing", async () => {
    h.getTenant.mockReturnValue(existingTenant());
    const { container } = renderWithProviders(<TenantSetupEmptyState />);

    await waitFor(() => expect(h.getTenant).toHaveBeenCalledTimes(1));
    expect(container).toBeEmptyDOMElement();
  });

  it("when the tenant check fails with a network error: renders nothing, does not block", async () => {
    h.getTenant.mockRejectedValue(new TypeError("Failed to fetch"));
    const { container } = renderWithProviders(<TenantSetupEmptyState />);

    await waitFor(() => expect(h.getTenant).toHaveBeenCalledTimes(1));
    expect(container).toBeEmptyDOMElement();
  });
});