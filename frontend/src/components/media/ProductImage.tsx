import type { ReactNode } from "react";
import { Image as ChakraImage, type ImageProps as ChakraImageProps } from "@chakra-ui/react";
import NextImage from "next/image";

type StyleProps = Omit<
  ChakraImageProps,
  | "src"
  | "alt"
  | "asChild"
  | "width"
  | "height"
  | "htmlWidth"
  | "htmlHeight"
  | "loading"
  | "sizes"
  | "fill"
  | "placeholder"
  | "fetchPriority"
  | "children"
>;

interface BaseProps extends StyleProps {
  /** Absolute product image URL from the API, or null when there is no photo. */
  src: string | null;
  alt: string;
  /** Rendered width hint for the srcset, e.g. "40px" or "(min-width: 48em) 352px, 100vw". */
  sizes: string;
  /** Tiny blurred data URL from the API, shown while the photo loads. */
  placeholder?: string | null;
  /**
   * The page's main image (likely its LCP): load it right away with high
   * fetch priority instead of lazily. Replaces Next 16's deprecated `priority`.
   */
  eager?: boolean;
  /** What each screen shows when the product has no photo. */
  fallback: ReactNode;
}

type SizeProps =
  | { width: number; height: number; fill?: never }
  | { fill: true; width?: never; height?: never };

export type ProductImageProps = BaseProps & SizeProps;

/**
 * Only an inline base64 WebP, PNG or JPEG is used as the blur placeholder:
 * the value ends up inside a CSS background-image, so anything else is dropped.
 */
const BLUR_DATA_URL = /^data:image\/(webp|png|jpeg);base64,[A-Za-z0-9+/]+={0,2}$/;

/**
 * Product photo served through the Next.js image optimizer (lazy loading
 * unless `eager`, srcset from `sizes`, WebP/AVIF, blur placeholder when the
 * API sends a valid one). Chakra style props style the rendered img.
 */
export function ProductImage({
  src,
  alt,
  sizes,
  placeholder,
  eager = false,
  fallback,
  width,
  height,
  fill,
  ...styleProps
}: ProductImageProps) {
  if (!src) return <>{fallback}</>;

  const blur =
    placeholder && BLUR_DATA_URL.test(placeholder)
      ? { placeholder: "blur" as const, blurDataURL: placeholder }
      : {};

  return (
    <ChakraImage asChild {...styleProps}>
      <NextImage
        src={src}
        alt={alt}
        sizes={sizes}
        width={width}
        height={height}
        fill={fill}
        loading={eager ? "eager" : "lazy"}
        fetchPriority={eager ? "high" : undefined}
        {...blur}
      />
    </ChakraImage>
  );
}
