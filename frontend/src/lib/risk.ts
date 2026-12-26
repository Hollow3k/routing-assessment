import type { LevelKey } from './api'

export const LEVELS: LevelKey[] = ['low', 'moderate', 'high', 'severe', 'no_travel']

export const LEVEL_LABEL: Record<LevelKey, string> = {
  low: 'Low',
  moderate: 'Moderate',
  high: 'High',
  severe: 'Severe',
  no_travel: 'No travel',
  unknown: 'Unknown',
}

/** Neighbouring colours stay distinct for every type of colour vision. */
export const LEVEL_COLOR: Record<LevelKey, string> = {
  low: '#2f9e8f',
  moderate: '#eda100',
  high: '#f0531c',
  severe: '#b3121d',
  no_travel: '#2a0f1e',
  unknown: '#a3a3ab',
}

export type HeatLayer = 'risk' | 'wind' | 'rain' | 'snow'

/** Where Moderate, High, Severe and No Travel begin. Used only to colour the heatmap:
    the server decides every risk level. */
const LIMITS = {
  wind: [25, 35, 45, 55],
  rain: [0.1, 0.25, 0.5, 1],
  snow: [0.5, 1, 2, 3],
}

/** A weather value on the same 0 to 1 scale as the server's risk intensity. */
export function toIntensity(layer: Exclude<HeatLayer, 'risk'>, value: number) {
  const limits = LIMITS[layer]
  let previous = 0
  for (const [index, limit] of limits.entries()) {
    if (value < limit) return (index + (value - previous) / (limit - previous)) / 4
    previous = limit
  }
  return 1
}
