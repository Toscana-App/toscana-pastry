import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { Provider } from "@/providers/ChakraProvider";
import { ProductCard } from "./ProductCard";
import type { ProductListItem } from "../types";

vi.mock("@/router/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn(), forward: vi.fn(), refresh: vi.fn(), prefetch: vi.fn() }),
  useParams: () => ({}),
  usePathname: () => "/",
  useSearchParams: () => new URLSearchParams(),
  Link: ({ href, children, ...rest }: { href: string; children: React.ReactNode; [key: string]: unknown }) => <a href={href} {...rest}>{children}</a>,
}))


const BASE: ProductListItem = {
  id: "1",
  name: "Torta de chocolate",
  category: "Tortas",
  price_final: 155000,
  price_per_serving: 19375,
  complete: true,
  available: true,
  image_url: null,
  image_placeholder: null,
  tags: [],
};

function renderCard(product: ProductListItem) {
  return render(
    <Provider>
      <ProductCard product={product} />
    </Provider>,
  );
}

afterEach(() => {
  cleanup();
});

describe("ProductCard", () => {
  it("muestra el badge 'En tienda' cuando el producto está publicado", () => {
    renderCard(BASE);

    expect(screen.getByText("En tienda")).toBeInTheDocument();
    expect(screen.queryByText("Oculto")).not.toBeInTheDocument();
    expect(screen.getByText(/\$\s1\.550,00/)).toBeInTheDocument();
  });

  it("muestra 'Oculto' cuando no está publicado", () => {
    renderCard({ ...BASE, available: false });

    expect(screen.getByText("Oculto")).toBeInTheDocument();
    expect(screen.queryByText("En tienda")).not.toBeInTheDocument();
  });

  it("prioriza el badge 'sin precio' en productos incompletos", () => {
    renderCard({
      ...BASE,
      price_final: null,
      price_per_serving: null,
      complete: false,
    });

    expect(screen.getByText("sin precio")).toBeInTheDocument();
    expect(screen.getByText("En tienda")).toBeInTheDocument();
  });

  it("marks a product whose allergens are not reviewed (US-RES-01)", () => {
    renderCard({ ...BASE, allergens: ["tree_nuts"], allergens_reviewed: false })
    expect(screen.getByText("Ingredientes sin revisar")).toBeInTheDocument()
  })
})
