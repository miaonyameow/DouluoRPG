import type { ComponentType } from "react";
import type { CharacterData, MartialSoul, ModManifest, SaveItem } from "../api/client";

export interface ModWidgetProps {
  manifest: ModManifest;
  state: Record<string, unknown>;
  character: CharacterData;
  save: SaveItem;
  onOpenModal: () => void;
  onRunAction: (action: string, payload?: Record<string, unknown>) => Promise<void>;
  onInsertInput: (text: string) => void;
}

export interface ModModalProps {
  open: boolean;
  onClose: () => void;
  manifest: ModManifest;
  state: Record<string, unknown>;
  character: CharacterData;
  save: SaveItem;
  /** Opt in to receiving rejected actions in the modal. Legacy callers use the global error banner. */
  onRunAction: (action: string, payload?: Record<string, unknown>, reportFailure?: boolean) => Promise<void>;
  onUpdateState: (nextState: Record<string, unknown>) => Promise<void>;
  onInsertInput: (text: string) => void;
}

export interface ModCreatorTemplatePatch {
  name?: string;
  title?: string;
  gender?: string;
  age?: string;
  appearance?: string;
  personality?: string;
  background?: string;
  soulPower?: number;
  innateSoulPower?: number;
  martialSouls?: MartialSoul[];
}

export interface ModCreatorProps {
  manifest: ModManifest;
  state: Record<string, unknown>;
  onChangeState: (nextState: Record<string, unknown>) => void;
  soulPower: number;
  martialSouls: MartialSoul[];
  onReplaceMartialSouls: (souls: MartialSoul[]) => void;
  onApplyTemplate?: (patch: ModCreatorTemplatePatch) => void;
}

export type ModSlot = "action" | "growth" | "world" | "battle" | "people" | "settings";
export interface FrontendModDefinition {
  slots?: Partial<Record<ModSlot, ComponentType<ModWidgetProps>>>;
  id: string;
  /** Optional journal presentation. Only one replaces the primary stats at a time. */
  journal?: {
    label: string;
    icon: "orbit" | "moon" | "snow" | "enso";
    preview: (state: ModWidgetProps["state"]) => string;
    alert?: (state: ModWidgetProps["state"]) => string;
    keepSoulPower?: (props: ModWidgetProps) => boolean;
    Status?: ComponentType<ModWidgetProps>;
    // Highest positive priority is the default when there is no player preference.
    priority?: (props: ModWidgetProps) => number;
  };
  /** Legacy widget available inside the character archive */
  LeftPanelWidget?: ComponentType<ModWidgetProps>;
  /** Full special UI modal opened via LeftPanel or TopBar */
  SpecialModal?: ComponentType<ModModalProps>;
  /** Optional configuration panel rendered inside Character Creator Step 3 when selected */
  CreatorConfigPanel?: ComponentType<ModCreatorProps>;
  /** Whether this MOD locks/replaces Douluo Martial Souls in Character Creator */
  locksMartialSouls?: boolean;
  /** Optional helper that supplies signature Martial Souls when enabled in Character Creator */
  getSignatureMartialSouls?: () => MartialSoul[];
}
