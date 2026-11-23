import { create } from 'zustand'

type PreferencesState = { dietaryFocus: string; setDietaryFocus: (focus: string) => void }

export const usePreferencesStore = create<PreferencesState>((set) => ({
  dietaryFocus: 'Your preferences, your way',
  setDietaryFocus: (dietaryFocus) => set({ dietaryFocus }),
}))
