import { Box } from "@chakra-ui/react"
import Image from "next/image"

const LOGOS = {
  horizontal: { file: "logo_horizontal", ext: "svg", ratio: 4766.81 / 1470.78, alt: "Toscana" },
  vertical: { file: "logo_vertical_tagline", ext: "webp", ratio: 5017.02 / 4662.21, alt: "Toscana, horneando momentos" },
} as const

interface BrandLogoProps {
  variant: keyof typeof LOGOS
  height: number
  priority?: boolean
}

export function BrandLogo({ variant, height, priority }: BrandLogoProps) {
  const { file, ext, ratio, alt } = LOGOS[variant]
  const size = { width: Math.round(height * ratio), height }

  return (
    <>
      <Box asChild display="block" _dark={{ display: "none" }}>
        <Image src={`/brand/${file}_ink.${ext}`} alt={alt} priority={priority} {...size} />
      </Box>
      <Box asChild display="none" _dark={{ display: "block" }}>
        <Image src={`/brand/${file}_cream.${ext}`} alt={alt} priority={priority} {...size} />
      </Box>
    </>
  )
}
