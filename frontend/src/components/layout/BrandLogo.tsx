import { Box } from "@chakra-ui/react"

const LOGOS = {
  horizontal: { file: "logo_horizontal", ext: "svg", ratio: 4766.81 / 1470.78, alt: "Toscana" },
  vertical: { file: "logo_vertical_tagline", ext: "webp", ratio: 5017.02 / 4662.21, alt: "Toscana, horneando momentos" },
} as const

interface BrandLogoProps {
  variant: keyof typeof LOGOS
  height: number
  priority?: boolean
}

export function BrandLogo({ variant, height }: BrandLogoProps) {
  const { file, ext, ratio, alt } = LOGOS[variant]
  const size = { width: Math.round(height * ratio), height }

  return (
    <>
      <Box asChild display="block" _dark={{ display: "none" }}>
        <img src={`/brand/${file}_ink.${ext}`} alt={alt} {...size} />
      </Box>
      <Box asChild display="none" _dark={{ display: "block" }}>
        <img src={`/brand/${file}_cream.${ext}`} alt={alt} {...size} />
      </Box>
    </>
  )
}
