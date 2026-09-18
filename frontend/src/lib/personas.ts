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
    colorClass: "bg-persona-purple-soft border-persona-purple text-persona-purple",
  },
  {
    id: "lucas",
    name: "Lucas",
    level: "beginner",
    colorClass: "bg-persona-blue-soft border-persona-blue text-persona-blue",
  },
  {
    id: "marcus",
    name: "Marcus",
    level: "advanced",
    colorClass: "bg-persona-amber-soft border-persona-amber text-persona-amber",
  },
];

export function personaById(id: string | null | undefined): Persona | undefined {
  return PERSONAS.find((p) => p.id === id);
}
