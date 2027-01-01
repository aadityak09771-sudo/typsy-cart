import { useMemo } from 'react';
import { useWindowDimensions } from 'react-native';

export interface ResponsiveMetrics {
  width: number;
  height: number;
  isLandscape: boolean;
  isSmallPhone: boolean;
  isTablet: boolean;
  isLargeTablet: boolean;
  isWide: boolean;
  horizontalPadding: number;
  gridGap: number;
  catalogMaxWidth: number;
  readingMaxWidth: number;
  authMaxWidth: number;
  modalSheetMaxWidth: number;
  productCols: number;
  categoryCols: number;
  topCategoryCols: number;
  footerTrustCols: number;
  productDetailSplit: boolean;
  carouselCardWidth: number;
  dayCardWidth: number;
  similarCardWidth: number;
  productGalleryHeight: number;
  welcomeHeightCap: number;
  getPromoCols: (itemCount: number, containerWidth?: number) => number;
  getGridCardWidth: (
    cols: number,
    options?: { maxContainerWidth?: number; padding?: number; gap?: number }
  ) => number;
}

/**
 * Computes exact card width for an already-measured inner grid container (zero extra horizontal padding),
 * keeping a 1dp sub-pixel rounding guard so multi-column flexWrap grids never wrap onto an extra row.
 */
export function computeGridCardWidth(
  containerWidth: number,
  cols: number,
  gap: number
): number {
  const safeCols = Math.max(1, cols);
  const safeWidth = Math.max(120, Math.floor(containerWidth));
  if (safeCols === 1) {
    return safeWidth;
  }
  return Math.max(
    96,
    Math.floor((safeWidth - gap * (safeCols - 1) - 1) / safeCols)
  );
}

/**
 * Computes deterministic responsive metrics from viewport dimensions so layouts
 * adapt smoothly across small phones, standard phones, foldables, tablets, and rotation.
 */
export function computeResponsiveMetrics(
  rawWidth: number,
  rawHeight: number
): ResponsiveMetrics {
  const width = Math.max(240, Math.round(rawWidth || 360));
  const height = Math.max(240, Math.round(rawHeight || 640));
  const isLandscape = width > height;
  const isSmallPhone = width < 360;
  const isTablet = width >= 600;
  const isLargeTablet = width >= 960;
  const isWide = isTablet;

  const horizontalPadding = isSmallPhone ? 10 : width >= 768 ? 20 : 14;
  const gridGap = isSmallPhone ? 8 : width >= 768 ? 14 : 10;

  const catalogMaxWidth = width >= 1200 ? 1160 : width;
  const readingMaxWidth = width >= 768 ? 780 : width;
  const authMaxWidth = width >= 540 ? 480 : width;
  const modalSheetMaxWidth = width >= 720 ? 540 : 440;

  const usableCatalogWidth =
    Math.min(width, catalogMaxWidth) - horizontalPadding * 2;

  const productCols =
    width >= 960 ? 4 : width >= 620 ? 3 : width >= 290 ? 2 : 1;

  const categoryCols =
    width >= 900 ? 5 : width >= 600 ? 4 : width >= 330 ? 3 : 2;

  const topCategoryCols =
    width >= 1120
      ? Math.max(4, Math.min(6, Math.floor((usableCatalogWidth + gridGap) / (210 + gridGap))))
      : width >= 860
        ? 4
        : width >= 520
          ? 3
          : width >= 300
            ? 2
            : 1;

  const footerTrustCols = width >= 760 ? 4 : width >= 300 ? 2 : 1;
  const productDetailSplit = width >= 768;

  const carouselCardWidth =
    width >= 900
      ? 196
      : width >= 600
        ? 178
        : Math.max(134, Math.min(166, Math.floor(usableCatalogWidth * 0.44)));

  const dayCardWidth =
    width >= 900
      ? 194
      : width >= 600
        ? 176
        : Math.max(140, Math.min(168, Math.floor(usableCatalogWidth * 0.45)));

  const similarCardWidth =
    width >= 900
      ? 200
      : width >= 600
        ? 182
        : Math.max(140, Math.min(176, Math.floor(usableCatalogWidth * 0.45)));

  const productGalleryHeight = Math.max(
    96,
    Math.min(144, Math.round(usableCatalogWidth / Math.max(1, productCols) * 0.62))
  );

  const welcomeHeightCap = isTablet
    ? isLandscape
      ? 240
      : 260
    : Math.max(175, Math.min(240, Math.round(width * 0.5)));

  const getPromoCols = (itemCount: number, containerWidth?: number): number => {
    const count = Math.max(1, itemCount);
    const basisW = containerWidth && containerWidth > 0 ? containerWidth : usableCatalogWidth;
    if (basisW < 270) {
      return 1;
    }
    if (width >= 900 && basisW >= 820) {
      return Math.min(Math.max(2, count), 4);
    }
    if (width >= 600 && basisW >= 540) {
      return Math.min(Math.max(2, count), 3);
    }
    return Math.min(Math.max(1, count), 2);
  };

  const getGridCardWidth = (
    cols: number,
    options?: { maxContainerWidth?: number; padding?: number; gap?: number }
  ): number => {
    const pad = options?.padding ?? horizontalPadding;
    const gap = options?.gap ?? gridGap;
    const containerW = Math.min(width, options?.maxContainerWidth ?? catalogMaxWidth);
    const innerW = Math.max(120, containerW - pad * 2);
    return computeGridCardWidth(innerW, cols, gap);
  };

  return {
    width,
    height,
    isLandscape,
    isSmallPhone,
    isTablet,
    isLargeTablet,
    isWide,
    horizontalPadding,
    gridGap,
    catalogMaxWidth,
    readingMaxWidth,
    authMaxWidth,
    modalSheetMaxWidth,
    productCols,
    categoryCols,
    topCategoryCols,
    footerTrustCols,
    productDetailSplit,
    carouselCardWidth,
    dayCardWidth,
    similarCardWidth,
    productGalleryHeight,
    welcomeHeightCap,
    getPromoCols,
    getGridCardWidth,
  };
}

/**
 * Reactive viewport hook for TipsyCart Android / cross-device responsiveness.
 */
export function useResponsiveLayout(): ResponsiveMetrics {
  const { width, height } = useWindowDimensions();
  return useMemo(() => computeResponsiveMetrics(width, height), [width, height]);
}
