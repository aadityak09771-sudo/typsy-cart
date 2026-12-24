import type { ComponentProps } from 'react';
import type { MaterialCommunityIcons } from '@expo/vector-icons';

export type MaterialIconName = ComponentProps<typeof MaterialCommunityIcons>['name'];

const CATEGORY_ICON_RULES: { match: string[]; icon: MaterialIconName }[] = [
  { match: ['vegetables-fruits', 'vegetable', 'fruit'], icon: 'food-apple-outline' },
  { match: ['groceries', 'grocery', 'atta', 'rice', 'spice'], icon: 'basket-outline' },
  { match: ['daily-essentials', 'essential', 'household', 'cleaning'], icon: 'home-variant-outline' },
  { match: ['beverages', 'juice', 'drink', 'tea', 'coffee'], icon: 'cup-outline' },
  { match: ['snacks-namkeen', 'snack', 'namkeen', 'biscuit'], icon: 'cookie-outline' },
  { match: ['chocolates', 'chocolate', 'ice-cream', 'sweet'], icon: 'candy-outline' },
  { match: ['frozen-food', 'frozen', 'ready-to-eat'], icon: 'snowflake' },
  { match: ['tipsy-fresh-cuts', 'chicken', 'fish', 'meat'], icon: 'food-steak' },
  { match: ['beauty-and-cosmetic', 'beauty', 'cosmetic', 'makeup'], icon: 'lipstick' },
  { match: ['personal-care', 'hygiene', 'bath', 'shampoo'], icon: 'bottle-tonic-outline' },
  { match: ['period-care', 'sanitary', 'menstrual'], icon: 'heart-pulse' },
  { match: ['baby-care', 'baby', 'diaper'], icon: 'baby-carriage' },
  { match: ['electronic-items', 'electronic', 'laptop', 'computer', 'mobile'], icon: 'laptop' },
  { match: ['women-wear', 'fashion', 'wear', 'clothing'], icon: 'tshirt-crew-outline' },
  { match: ['fashion-jewellery', 'jewellery', 'earring', 'necklace'], icon: 'diamond-stone' },
  { match: ['bags-and-luggage', 'bag', 'luggage', 'travel'], icon: 'bag-personal-outline' },
  { match: ['fragrance', 'perfume'], icon: 'spray' },
  { match: ['tools-accessories', 'tool', 'hardware'], icon: 'wrench-outline' },
  { match: ['plastic-items', 'plastic', 'container', 'bucket'], icon: 'archive-outline' },
  { match: ['pooja', 'puja'], icon: 'candle' },
  { match: ['gajak-chikki', 'gajak', 'chikki'], icon: 'gift-outline' },
];

export function getCategoryVectorIcon(slugOrName?: string | null): MaterialIconName {
  const key = String(slugOrName ?? '').trim().toLowerCase();
  if (!key) {
    return 'apps';
  }
  for (const rule of CATEGORY_ICON_RULES) {
    if (rule.match.some((token) => key.includes(token))) {
      return rule.icon;
    }
  }
  return 'tag-outline';
}
