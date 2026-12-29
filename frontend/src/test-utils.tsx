import { ChakraProvider, LocaleProvider } from "@chakra-ui/react";
import { render } from "@testing-library/react";
import type { RenderOptions } from "@testing-library/react";
import { system } from "@/components/ui/theme";

function withProviders(ui: React.ReactElement) {
  return (
    <ChakraProvider value={system}>
      <LocaleProvider locale="es-AR">{ui}</LocaleProvider>
    </ChakraProvider>
  );
}

export function renderWithProviders(
  ui: React.ReactElement,
  options?: RenderOptions
) {
  const result = render(withProviders(ui), options);
  // rerender preservando el wrapper de providers (el rerender plano de
  // testing-library reemplaza la raíz y pierde el contexto de Chakra).
  const rerender = (next: React.ReactElement) =>
    result.rerender(withProviders(next));
  return { ...result, rerender };
}
