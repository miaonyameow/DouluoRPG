import type { StoryFontSize } from "../../api/client";

const pixelSizeMap = {
  sm: "font-pixel text-xs leading-6",
  md: "font-pixel text-[13px] leading-7",
  lg: "font-pixel text-sm leading-8",
  xl: "font-pixel text-[15px] leading-8",
} as const;

const storySizeMap = {
  sm: "font-story text-[14px] leading-7",
  md: "font-story text-[16px] leading-8",
  lg: "font-story text-[18px] leading-8",
  xl: "font-story text-[20px] leading-9",
} as const;

export function storyStyle(pixel:boolean,size:StoryFontSize) {
  return pixel ? pixelSizeMap[size] : storySizeMap[size];
}
