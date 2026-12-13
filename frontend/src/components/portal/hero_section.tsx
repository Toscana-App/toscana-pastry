"use client"

import { Badge, Box, Button, Container, Flex, Grid, Heading, Icon, Stack, Text } from "@chakra-ui/react"
import Image from "next/image"
import NextLink from "next/link"
import { HeroSearchNav } from "@/components/layout/HeroSearchNav"

type HeroIcon = "wheat-off" | "leaf" | "cake-slice"

interface HeroAttribute {
  label: string
  status: string
  icon: HeroIcon
}

export const HERO_ATTRIBUTES: readonly HeroAttribute[] = [
  { label: "Sin gluten", status: "Sin harina de trigo", icon: "wheat-off" },
  { label: "Harina de almendras", status: "100 % en cada receta", icon: "leaf" },
  { label: "Artesanal", status: "Sin conservantes", icon: "cake-slice" },
]

/**
 * Image for the HERO_MAIN slot. Only real Toscana product photos go here;
 * until one exists it holds a decorative placeholder made from the brand
 * isotype, so the alt text stays empty.
 */
export const HERO_IMAGE = { src: "/images/hero/placeholder.svg", alt: "" } as const

export const HERO_IMAGE_SIZES = "(min-width: 48em) 42vw, 100vw"

export const CATALOG_ANCHOR = "catalogo"

const ENTRANCE = "600ms cubic-bezier(0.16, 1, 0.3, 1) both"
const WELCOME_DELAY_MS = 0
const ACCENT_DELAY_MS = 150
const CARD_BASE_DELAY_MS = 200
const CARD_STAGGER_MS = 90

const ARCH_RADIUS = { borderTopRadius: "full", borderBottomRadius: "2xl" } as const

function HeroImage() {
  return (
    <Box position="relative">
      <Box
        data-testid="hero-image-accent"
        aria-hidden="true"
        display={{ base: "none", md: "block" }}
        position="absolute"
        top="4"
        left="4"
        right="-4"
        bottom="-4"
        bg="brand.muted"
        {...ARCH_RADIUS}
        animation={`hero-slide ${ENTRANCE}`}
        animationDelay={`${ACCENT_DELAY_MS}ms`}
        _motionReduce={{ animation: "none" }}
      />
      <Box
        data-testid="hero-image-frame"
        position="relative"
        overflow="hidden"
        bg="bg.muted"
        {...ARCH_RADIUS}
        aspectRatio={{ base: 4 / 3, md: 4 / 5 }}
        maxH={{ lg: "560px" }}
      >
        {/* The dark-mode inversion only applies while the slot holds the placeholder (remove it with the real photo). */}
        <Box asChild objectFit="cover" _dark={{ filter: "invert(1)" }}>
          <Image src={HERO_IMAGE.src} alt={HERO_IMAGE.alt} fill sizes={HERO_IMAGE_SIZES} priority />
        </Box>
      </Box>
    </Box>
  )
}

function HeroBenefits() {
  return (
    <Box
      as="ul"
      role="list"
      aria-label="Etiquetas del catálogo"
      listStyleType="none"
      mt={{ base: 10, lg: 14 }}
      display="grid"
      gridTemplateColumns={{ base: "1fr", md: "repeat(3, minmax(0, 1fr))" }}
      bg="bg.panel"
      borderWidth="1px"
      borderColor="border"
      rounded="xl"
      overflow="hidden"
      divideY={{ base: "1px", md: "0px" }}
      divideX={{ base: "0px", md: "1px" }}
      divideColor="border"
    >
      {HERO_ATTRIBUTES.map(({ label, status, icon }, index) => (
        <Flex
          as="li"
          key={label}
          direction={{ base: "row", md: "column" }}
          align="center"
          gap={{ base: 3.5, md: 2.5 }}
          minH="16"
          px={4}
          py={{ base: 3, md: 5 }}
          textAlign={{ base: "start", md: "center" }}
          animation={`hero-rise ${ENTRANCE}`}
          animationDelay={`${CARD_BASE_DELAY_MS + index * CARD_STAGGER_MS}ms`}
          _motionReduce={{ animation: "none" }}
        >
          <Flex
            flex="none"
            boxSize="10"
            rounded="full"
            bg="brand.subtle"
            color="brand.fg"
            align="center"
            justify="center"
            aria-hidden="true"
          >
            <Icon boxSize="5" asChild>
              <svg data-icon={icon} aria-hidden="true" focusable="false">
                <use href={`#${icon}`} />
              </svg>
            </Icon>
          </Flex>
          <Box>
            <Text fontWeight="semibold" color="fg">
              {label}
            </Text>
            <Text fontSize="sm" fontWeight="medium" color="green.fg">
              {status}
            </Text>
          </Box>
        </Flex>
      ))}
    </Box>
  )
}

export function HeroSection() {
  return (
    <Box as="section" aria-labelledby="hero-title" bg="bg" borderBottomWidth="1px" borderColor="border.muted">
      <HeroSearchNav />
      <Container maxW="6xl" px={{ base: 6, md: 8 }} pt={{ base: 8, md: 12, lg: 16 }} pb={{ base: 12, md: 16 }}>
        <Grid
          templateColumns={{ base: "1fr", md: "minmax(0, 7fr) minmax(0, 5fr)", lg: "minmax(0, 6fr) minmax(0, 5fr)" }}
          gap={{ base: 8, md: 10, lg: 12 }}
          alignItems="center"
        >
          <Box
            textAlign="start"
            animation={`hero-rise ${ENTRANCE}`}
            animationDelay={`${WELCOME_DELAY_MS}ms`}
            _motionReduce={{ animation: "none" }}
          >
            <Badge colorPalette="brand" variant="subtle" size="md" rounded="full" gap={2} mb={4}>
              <Box as="span" boxSize="1.5" rounded="full" bg="brand.solid" aria-hidden="true" />
              Horneando momentos
            </Badge>

            <Heading
              as="h1"
              id="hero-title"
              fontSize={{ base: "4xl", md: "5xl", xl: "6xl" }}
              fontWeight="extrabold"
              lineHeight="1.05"
              color="fg"
              maxW="16ch"
              css={{ textWrap: "balance" }}
            >
              Pastelería sin gluten,{" "}
              <Box as="span" display="block" color="brand.fg">
                con harina de almendras.
              </Box>
            </Heading>

            <Text
              mt={{ base: 5, md: 6 }}
              maxW="52ch"
              fontSize={{ base: "md", md: "lg" }}
              lineHeight="tall"
              color="fg.muted"
              css={{ textWrap: "pretty" }}
            >
              Budines, tortas y pasta frola hechos con harina de almendras en lugar de trigo. Pedí con los precios de tu lista y
              seguí tu pedido hasta que llega.
            </Text>

            <Stack direction={{ base: "column", sm: "row" }} gap={3} mt={7}>
              <Button asChild colorPalette="brand" size="xl" w={{ base: "full", sm: "auto" }} fontWeight="bold" className="group">
                <a href={`#${CATALOG_ANCHOR}`}>
                  Ver el catálogo
                  <Icon
                    asChild
                    boxSize={4}
                    transition="transform 200ms ease-out"
                    _groupHover={{ transform: "translateX(4px)" }}
                    _groupFocusVisible={{ transform: "translateX(4px)" }}
                    _motionReduce={{ transition: "none" }}
                  >
                    <svg aria-hidden="true" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.75} d="M17 8l4 4m0 0l-4 4m4-4H3" />
                    </svg>
                  </Icon>
                </a>
              </Button>

              <Button asChild variant="outline" size="xl" borderColor="fg.muted" w={{ base: "full", sm: "auto" }}>
                <NextLink href="/my-orders">Mis pedidos</NextLink>
              </Button>
            </Stack>
          </Box>

          <HeroImage />
        </Grid>

        <HeroBenefits />
      </Container>
    </Box>
  )
}
