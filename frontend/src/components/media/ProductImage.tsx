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
  /** What each screen shows when the product has no photo. */
  fallback: ReactNode;
}

type SizeProps =
  | { width: number; height: number; fill?: never }
  | { fill: true; width?: never; height?: never };

export type ProductImageProps = BaseProps & SizeProps;

/**
 * Product photo served through the Next.js image optimizer (lazy loading,
 * srcset from `sizes`, WebP/AVIF, blur placeholder when the API sends one).
 * Chakra style props style the rendered img.
 */
export function ProductImage({
  src,
  alt,
  sizes,
  placeholder,
  fallback,
  width,
  height,
  fill,
  ...styleProps
}: ProductImageProps) {
  if (!src) return <>{fallback}</>;

  return (
    <ChakraImage asChild {...styleProps}>
      <NextImage
        src={src}
        alt={alt}
        sizes={sizes}
        width={width}
        height={height}
        fill={fill}
        loading="lazy"
        {...(placeholder ? { placeholder: "blur", blurDataURL: placeholder } : {})}
      />
    </ChakraImage>
  );
}
