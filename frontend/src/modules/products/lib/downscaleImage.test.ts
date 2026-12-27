import { describe, expect, it } from "vitest";
import {
  MAX_UPLOAD_SIDE,
  REENCODE_MIN_BYTES,
  planDownscale,
  prepareImageForUpload,
} from "./downscaleImage";

function fileOf(sizeBytes: number, type = "image/jpeg", name = "foto.jpg"): File {
  return new File([new Uint8Array(sizeBytes)], name, { type });
}

describe("planDownscale", () => {
  it("keeps small files untouched even if their dimensions are large", () => {
    const plan = planDownscale(200 * 1024, 4000, 3000);
    expect(plan.encode).toBe(false);
  });

  it("re-encodes large files and caps the long side at the server limit", () => {
    const plan = planDownscale(2 * 1024 * 1024, 4000, 3000);
    expect(plan.encode).toBe(true);
    expect(plan.width).toBe(MAX_UPLOAD_SIDE);
    expect(plan.height).toBe(Math.round(3000 * (MAX_UPLOAD_SIDE / 4000)));
  });

  it("re-encodes large files that already fit the cap without resizing", () => {
    const plan = planDownscale(
      1024 * 1024,
      MAX_UPLOAD_SIDE,
      MAX_UPLOAD_SIDE,
    );
    expect(plan.encode).toBe(true);
    expect(plan.width).toBe(MAX_UPLOAD_SIDE);
    expect(plan.height).toBe(MAX_UPLOAD_SIDE);
  });

  it("caps the long side for portrait images too", () => {
    const plan = planDownscale(2 * 1024 * 1024, 3000, 4000);
    expect(plan.encode).toBe(true);
    expect(plan.width).toBe(Math.round(3000 * (MAX_UPLOAD_SIDE / 4000)));
    expect(plan.height).toBe(MAX_UPLOAD_SIDE);
  });

  it("does not encode when dimensions are unknown or invalid", () => {
    expect(planDownscale(2 * 1024 * 1024, 0, 3000).encode).toBe(false);
    expect(planDownscale(2 * 1024 * 1024, -5, 3000).encode).toBe(false);
  });

  it("uses the file size threshold as the encode boundary", () => {
    expect(planDownscale(REENCODE_MIN_BYTES, 4000, 3000).encode).toBe(false);
    expect(
      planDownscale(REENCODE_MIN_BYTES + 1, 4000, 3000).encode,
    ).toBe(true);
  });
});

describe("prepareImageForUpload", () => {
  it("returns the same file for unsupported types", async () => {
    const file = fileOf(2 * 1024 * 1024, "image/gif", "anim.gif");
    await expect(prepareImageForUpload(file)).resolves.toBe(file);
  });

  it("returns the same file for small supported files", async () => {
    const file = fileOf(100 * 1024);
    await expect(prepareImageForUpload(file)).resolves.toBe(file);
  });

  it("falls back to the original file when the browser cannot decode it", async () => {
    // jsdom has no createImageBitmap: a big supported file must come back
    // untouched so the server's validation still applies.
    const file = fileOf(2 * 1024 * 1024);
    await expect(prepareImageForUpload(file)).resolves.toBe(file);
  });

  it("draws the bitmap while it is still open (close happens after drawImage)", async () => {
    // Browsers throw when drawing a closed ImageBitmap. If prepareImageForUpload
    // closed the bitmap before drawImage, the encode would silently fall back
    // to the original file and the upload would ship the unshrunken image.
    const file = fileOf(2 * 1024 * 1024);

    const fakeBitmap = {
      width: 4000,
      height: 3000,
      closed: false,
      close() {
        this.closed = true;
      },
    };
    const originalCreate = (globalThis as Record<string, unknown>).createImageBitmap;
    (globalThis as Record<string, unknown>).createImageBitmap = () =>
      Promise.resolve(fakeBitmap);

    const canvas = document.createElement("canvas");
    const originalCreateElement = document.createElement.bind(document);
    document.createElement = (tag: string) =>
      tag === "canvas"
        ? Object.assign(canvas, {
            getContext: () => ({
              drawImage: (bitmap: { closed?: boolean }) => {
                if (bitmap.closed) {
                  throw new Error("ImageBitmap is closed");
                }
              },
            }),
            toBlob: (cb: (blob: Blob | null) => void) =>
              cb(new Blob(["fake-webp"], { type: "image/webp" })),
          })
        : originalCreateElement(tag);

    try {
      const result = await prepareImageForUpload(file);
      expect(result).not.toBe(file);
      expect(result.type).toBe("image/webp");
    } finally {
      document.createElement = originalCreateElement;
      if (originalCreate === undefined) {
        delete (globalThis as Record<string, unknown>).createImageBitmap;
      } else {
        (globalThis as Record<string, unknown>).createImageBitmap = originalCreate;
      }
    }
  });
});
