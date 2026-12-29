import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithProviders } from "@/test-utils";

vi.mock("@/router/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn(), forward: vi.fn(), refresh: vi.fn(), prefetch: vi.fn() }),
  useParams: () => ({}),
  usePathname: () => "/",
  useSearchParams: () => new URLSearchParams(),
  Link: ({ href, children, ...rest }: { href: string; children: React.ReactNode; [key: string]: unknown }) => <a href={href} {...rest}>{children}</a>,
}));

;
vi.mock("@/contexts/AuthContext", () => ({ useAuth: () => ({ user: { role: "staff" } }) }));
vi.mock("@/modules/shared/useDebounce", () => ({ useDebounce: <T,>(v: T) => v }));
vi.mock("@/modules/products/service", () => ({
  productsService: { list: vi.fn(), getDetail: vi.fn() },
}));
vi.mock("../service", () => ({
  customersService: { list: vi.fn(), create: vi.fn() },
  ordersService: { getDetail: vi.fn(), create: vi.fn(), update: vi.fn(), preview: vi.fn() },
  insufficientStockOf: vi.fn(() => null),
}));

import { productsService } from "@/modules/products/service";
import { customersService, ordersService } from "../service";
import { OrderWizard } from "./OrderWizard";

const FLAVORED = "33333333-3333-4333-8333-333333333333";
const PLAIN = "22222222-2222-4222-8222-222222222222";
const CUSTOMER = "11111111-1111-4111-8111-111111111111";

function variant(id: string, name: string, position: number) {
  return {
    id, name, available: true, position, extras: [], complete: true,
    missing_ingredients: [], price: null, price_per_serving: null, prices: null,
  };
}

beforeEach(() => {
  vi.mocked(productsService.list).mockResolvedValue({
    items: [
      { id: PLAIN, name: "Alfajor", complete: true, variant_count: 0 },
      { id: FLAVORED, name: "Budín mediano", complete: true, variant_count: 2 },
    ],
  } as never);
  vi.mocked(productsService.getDetail).mockResolvedValue({
    id: FLAVORED,
    variants: [variant("v-choco", "Chocolate", 1), variant("v-vaini", "Vainilla", 2)],
  } as never);
  vi.mocked(customersService.list).mockResolvedValue({
    items: [{ id: CUSTOMER, name: "Ana", phone: "11" }],
  } as never);
  vi.mocked(ordersService.create).mockReset().mockResolvedValue({ id: "new-1" } as never);
});

async function pickProduct(line: number, name: string) {
  const select = screen.getByRole("combobox", { name: `Producto de la línea ${line}` });
  await waitFor(() => expect(screen.getAllByRole("option", { name: name }).length).toBeGreaterThan(0));
  await userEvent.selectOptions(select, name);
}

describe("OrderWizard — sabor por ítem (US-SAB-05)", () => {
  it("un producto sin sabores no muestra el selector de sabor", async () => {
    renderWithProviders(<OrderWizard />);
    await pickProduct(1, "Alfajor");
    expect(screen.queryByRole("combobox", { name: "Sabor de la línea 1" })).not.toBeInTheDocument();
  });

  it("un producto con sabores pide el sabor y lo manda en el pedido", async () => {
    const user = userEvent.setup();
    renderWithProviders(<OrderWizard />);
    await waitFor(() =>
      expect(screen.getByRole("option", { name: "Ana · 11" })).toBeInTheDocument(),
    );
    await user.selectOptions(screen.getByRole("combobox", { name: "Elegir cliente" }), "Ana · 11");
    await pickProduct(1, "Budín mediano");

    const flavor = await screen.findByRole("combobox", { name: "Sabor de la línea 1" });
    await user.click(screen.getByRole("button", { name: "Crear pedido" }));
    expect(await screen.findByText("Elegí un sabor en la línea 1")).toBeInTheDocument();
    expect(ordersService.create).not.toHaveBeenCalled();

    await waitFor(() => expect(flavor).toBeEnabled());
    await user.selectOptions(flavor, "Chocolate");
    await user.click(screen.getByRole("button", { name: "Crear pedido" }));
    await waitFor(() =>
      expect(ordersService.create).toHaveBeenCalledWith(
        expect.objectContaining({
          items: [{ product_id: FLAVORED, variant_id: "v-choco", qty: 1, portions: null, note: "" }],
        }),
      ),
    );
  });
});
