import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderWithProviders as render } from "../../test-utils";
import CartPage from "./CartPage";
import type { CartResponse } from "@/types/orders";

vi.mock("@/router/navigation", () => ({
  Link: ({ children, href }: { children: React.ReactNode; href: string }) => (
    <a href={href}>{children}</a>
  ),

  useRouter: vi.fn(() => ({
    push: vi.fn(),
    replace: vi.fn(),
    back: vi.fn(),
    forward: vi.fn(),
    refresh: vi.fn(),
    prefetch: vi.fn(),
  })),
}));

vi.mock("@/services/cartService", () => ({
  fetchCart: vi.fn(),
  setCartItemQty: vi.fn(),
  removeCartLine: vi.fn(),
  applyCoupon: vi.fn(),
  removeCoupon: vi.fn(),
}));
vi.mock("@/lib/toaster", () => ({
  toaster: { create: vi.fn() },
}));

import { fetchCart, setCartItemQty, removeCartLine, applyCoupon, removeCoupon } from "@/services/cartService";

const mockCart: CartResponse = {
  audience: "customer",
  items: [
    {
      line_id: "line-prod-1",
      product_id: "prod-1",
      name: "Torta",
      unit_price: "1000.00",
      qty: 2,
      total: "2000.00",
    },
    {
      line_id: "line-prod-2",
      product_id: "prod-2",
      name: "Alfajor",
      unit_price: "200.00",
      qty: 1,
      total: "200.00",
    },
  ],
  subtotal: "2200.00",
  total: "2200.00",
  discount_amount: "0.00",
  coupon: null,
};

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(fetchCart).mockResolvedValue(mockCart);
  vi.mocked(setCartItemQty).mockResolvedValue(mockCart);
  vi.mocked(removeCartLine).mockResolvedValue(mockCart);
  vi.mocked(applyCoupon).mockResolvedValue(mockCart);
  vi.mocked(removeCoupon).mockResolvedValue(mockCart);
});

describe("CartPage", () => {
  it("should render cart with items", async () => {
    vi.mocked(fetchCart).mockResolvedValue(mockCart);
    
    render(<CartPage />);
    
    await waitFor(() => {
      expect(screen.getByText("Tu carrito")).toBeInTheDocument();
      expect(screen.getByText("Torta")).toBeInTheDocument();
      expect(screen.getByText("Alfajor")).toBeInTheDocument();
    });
  });

  it("should show empty cart when no items", async () => {
    const emptyCart: CartResponse = {
      audience: "customer",
      items: [],
      subtotal: "0.00",
      total: "0.00",
      discount_amount: "0.00",
      coupon: null,
    };
    vi.mocked(fetchCart).mockResolvedValue(emptyCart);
    
    render(<CartPage />);
    
    await waitFor(() => {
      expect(screen.getByText("Tu carrito está vacío")).toBeInTheDocument();
    });
    expect(
      screen.getByText("Agregá productos desde el catálogo para empezar.")
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ver catálogo" })).toBeInTheDocument();
  });

  it("should format money amounts as ARS currency", async () => {
    render(<CartPage />);

    await waitFor(() => {
      expect(screen.getByText("Torta")).toBeInTheDocument();
    });

    const text = (document.body.textContent ?? "").replace(/\s/g, " ");
    expect(text).toMatch(/\$ 1\.000,00 c\/u/);
    expect(text).toMatch(/\$ 2\.000,00/);
    expect(text).toMatch(/\$ 2\.200,00/);
  });

  it("should increase item quantity when plus button clicked", async () => {
    vi.mocked(fetchCart).mockResolvedValue(mockCart);
    
    render(<CartPage />);
    
    await waitFor(() => {
      expect(screen.getByText("Torta")).toBeInTheDocument();
    });
    
    const plusButton = screen.getAllByRole("button", { name: /Agregar un Torta/ })[0];
    fireEvent.click(plusButton);
    
    await waitFor(() => {
      expect(setCartItemQty).toHaveBeenCalledWith("prod-1", null, 3);
    });
  });

  it("should apply coupon when form submitted", async () => {
    render(<CartPage />);
    
    await waitFor(() => {
      expect(screen.getByPlaceholderText("Código de cupón…")).toBeInTheDocument();
    });
    
    const couponInput = screen.getByPlaceholderText("Código de cupón…");
    const applyButton = screen.getByRole("button", { name: /Aplicar/ });
    
    fireEvent.change(couponInput, { target: { value: "DESCUENTO10" } });
    fireEvent.click(applyButton);
    
    await waitFor(() => {
      expect(applyCoupon).toHaveBeenCalledWith("DESCUENTO10");
    });
  });

  it("should apply coupon only once when Enter is pressed in the input", async () => {
    render(<CartPage />);

    await waitFor(() => {
      expect(screen.getByPlaceholderText("Código de cupón…")).toBeInTheDocument();
    });

    const couponInput = screen.getByPlaceholderText("Código de cupón…");
    fireEvent.change(couponInput, { target: { value: "ENTERSOLO" } });
    fireEvent.keyDown(couponInput, { key: "Enter" });
    fireEvent.submit(couponInput);

    await waitFor(() => {
      expect(applyCoupon).toHaveBeenCalledWith("ENTERSOLO");
    });
    expect(applyCoupon).toHaveBeenCalledTimes(1);
  });

  describe("con sabores (US-SAB-04)", () => {
    const variantCart: CartResponse = {
      ...mockCart,
      items: [
        {
          line_id: "l1",
          product_id: "p9",
          variant_id: "v1",
          variant_name: "Chocolate",
          name: "Budín mediano",
          unit_price: "9000.00",
          qty: 2,
          total: "18000.00",
        },
        {
          line_id: "l2",
          product_id: "p9",
          variant_id: "v2",
          variant_name: "Vainilla",
          name: "Budín mediano",
          unit_price: "8500.00",
          qty: 1,
          total: "8500.00",
        },
        {
          line_id: "l3",
          product_id: "p9",
          variant_id: "v3",
          variant_name: "Limón",
          name: "Budín mediano",
          unit_price: "0",
          qty: 1,
          total: "0",
          available: false,
          issue: "variant_not_available",
        },
      ],
    };

    it("muestra una línea por sabor con su precio, cantidad y total", async () => {
      vi.mocked(fetchCart).mockResolvedValue(variantCart);
      render(<CartPage />);

      expect(await screen.findByText("Budín mediano · Chocolate")).toBeInTheDocument();
      expect(screen.getByText("Budín mediano · Vainilla")).toBeInTheDocument();
      const text = (document.body.textContent ?? "").replace(/\s/g, " ");
      expect(text).toMatch(/\$ 9\.000,00 c\/u/);
      expect(text).toMatch(/\$ 18\.000,00/);
      expect(text).toMatch(/\$ 8\.500,00 c\/u/);
    });

    it("+/- de chocolate fija esa línea con su sabor y no toca vainilla", async () => {
      vi.mocked(fetchCart).mockResolvedValue(variantCart);
      render(<CartPage />);

      fireEvent.click(
        await screen.findByRole("button", { name: "Agregar un Budín mediano · Chocolate" }),
      );

      await waitFor(() => expect(setCartItemQty).toHaveBeenCalledWith("p9", "v1", 3));
      expect(setCartItemQty).toHaveBeenCalledTimes(1);
    });

    it("quitar borra solo la línea por su line_id", async () => {
      vi.mocked(fetchCart).mockResolvedValue(variantCart);
      render(<CartPage />);

      fireEvent.click(
        await screen.findByRole("button", { name: "Quitar Budín mediano · Chocolate del carrito" }),
      );

      await waitFor(() => expect(removeCartLine).toHaveBeenCalledWith("l1"));
    });

    it("una línea cuyo sabor ya no se vende pide quitarla", async () => {
      vi.mocked(fetchCart).mockResolvedValue(variantCart);
      render(<CartPage />);

      expect(await screen.findByText("Budín mediano · Limón")).toBeInTheDocument();
      expect(screen.getByText("No disponible")).toBeInTheDocument();
      expect(
        screen.getByText("Este sabor ya no está a la venta. Quitalo del carrito."),
      ).toBeInTheDocument();
      expect(
        screen.getByRole("button", { name: "Agregar un Budín mediano · Limón" }),
      ).toBeDisabled();
      expect(
        screen.getByRole("button", { name: "Quitar Budín mediano · Limón del carrito" }),
      ).toBeEnabled();
    });
  });
});
