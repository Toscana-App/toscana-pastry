import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useStorefront } from "./useStorefront";

const mocks = vi.hoisted(() => ({ fetchStorefront: vi.fn() }));

vi.mock("../service", () => ({ fetchStorefront: mocks.fetchStorefront }));

const INFO = { pickup_address: "Calle de ejemplo 123", pickup_hours: "de 9 a 18" };

describe("useStorefront", () => {
  beforeEach(() => {
    mocks.fetchStorefront.mockReset();
  });

  it("loads the pickup data", async () => {
    mocks.fetchStorefront.mockResolvedValueOnce(INFO);
    const { result } = renderHook(() => useStorefront());

    expect(result.current.kind).toBe("loading");
    await waitFor(() => expect(result.current).toEqual({ kind: "ready", info: INFO }));
  });

  it("reports a failed request as an error and loads again on retry", async () => {
    mocks.fetchStorefront.mockRejectedValueOnce(new Error("red")).mockResolvedValueOnce(INFO);
    const { result } = renderHook(() => useStorefront());

    await waitFor(() => expect(result.current.kind).toBe("error"));
    act(() => {
      if (result.current.kind === "error") result.current.retry();
    });
    expect(result.current.kind).toBe("loading");
    await waitFor(() => expect(result.current).toEqual({ kind: "ready", info: INFO }));
    expect(mocks.fetchStorefront).toHaveBeenCalledTimes(2);
  });
});
