/**
 * Client-side preparation of product photos before upload.
 *
 * The backend re-encodes every upload to WebP capped at 2048 px on its long
 * side (domain/image_normalize.py), so anything the browser can shrink before
 * the POST is bytes that would travel for nothing. The server stays the
 * authority: whatever we produce here must be a valid JPEG/PNG/WebP that its
 * validation accepts, and any failure here must fall back to the original
 * file so its 422 codes still apply.
 */

/** Mirror of the backend's MAX_IMAGE_SIDE cap. */
export const MAX_UPLOAD_SIDE = 2048;

/** Below this size the network saving is not worth an extra encode. */
export const REENCODE_MIN_BYTES = 300 * 1024;

/** The backend re-encodes at WebP quality 85 anyway; this only trims bytes. */
export const UPLOAD_QUALITY = 0.8;

const SUPPORTED_TYPES = ["image/jpeg", "image/png", "image/webp"];

export interface DownscalePlan {
  /** false: send the file exactly as the user picked it. */
  encode: boolean;
  width: number;
  height: number;
}

/**
 * Pure decision: re-encode only files whose size pays for it, and shrink the
 * long side to the server cap (aspect ratio preserved) when needed.
 */
export function planDownscale(
  sizeBytes: number,
  width: number,
  height: number,
  maxSide: number = MAX_UPLOAD_SIDE,
): DownscalePlan {
  if (sizeBytes <= REENCODE_MIN_BYTES || width <= 0 || height <= 0) {
    return { encode: false, width, height };
  }
  const longSide = Math.max(width, height);
  if (longSide <= maxSide) {
    return { encode: true, width, height };
  }
  const scale = maxSide / longSide;
  return {
    encode: true,
    width: Math.max(1, Math.round(width * scale)),
    height: Math.max(1, Math.round(height * scale)),
  };
}

/**
 * Browser glue: returns a WebP `File` when it is cheaper to encode here, and
 * the original file whenever the browser cannot or should not process it.
 */
export async function prepareImageForUpload(file: File): Promise<File> {
  if (!SUPPORTED_TYPES.includes(file.type) || file.size <= REENCODE_MIN_BYTES) {
    return file;
  }
  if (typeof createImageBitmap === "undefined") {
    return file;
  }
  let bitmap: ImageBitmap;
  try {
    // "from-image" applies EXIF orientation, matching the backend's
    // exif_transpose so stored photos are not rotated wrong.
    bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
  } catch {
    return file;
  }
  const plan = planDownscale(file.size, bitmap.width, bitmap.height);
  try {
    if (!plan.encode) {
      return file;
    }
    const canvas = document.createElement("canvas");
    canvas.width = plan.width;
    canvas.height = plan.height;
    const context = canvas.getContext("2d");
    if (!context) {
      return file;
    }
    // The bitmap stays open until the draw is done: a closed ImageBitmap
    // cannot be drawn, and the fallback would silently ship the original.
    context.drawImage(bitmap, 0, 0, plan.width, plan.height);
    const blob = await new Promise<Blob | null>((resolve) => {
      canvas.toBlob(resolve, "image/webp", UPLOAD_QUALITY);
    });
    if (!blob) {
      return file;
    }
    const base = file.name.replace(/\.[^.]+$/, "") || "imagen";
    return new File([blob], `${base}.webp`, { type: "image/webp" });
  } catch {
    return file;
  } finally {
    bitmap.close();
  }
}
