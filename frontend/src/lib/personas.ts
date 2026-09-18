// Mirrors the hardcoded PERSONAS dict in backend/app/chat/persona.py.
// Not fetched from an API — there's no list-personas route, so this is kept
// in sync by hand. Dual-learner mode always uses lucas + marcus (the
// backend's default pairing).

export type Persona = {
  id: string;
  name: string;
  level: string;
  colorClass: string;
};

export const PERSONAS: Persona[] = [
  {
    id: "pranav",
    name: "Pranav",
    level: "expert",
    colorClass:
      "bg-purple-50 border-purple-200 text-purple-900 dark:bg-purple-950/40 dark:border-purple-800 dark:text-purple-200",
  },
  {
    id: "lucas",
    name: "Lucas",
    level: "beginner",
    colorClass:
      "bg-blue-50 border-blue-200 text-blue-900 dark:bg-blue-950/40 dark:border-blue-800 dark:text-blue-200",
  },
  {
    id: "marcus",
    name: "Marcus",
    level: "advanced",
    colorClass:
      "bg-amber-50 border-amber-200 text-amber-900 dark:bg-amber-950/40 dark:border-amber-800 dark:text-amber-200",
  },
];

export function personaById(id: string | null | undefined): Persona | undefined {
  return PERSONAS.find((p) => p.id === id);
}
