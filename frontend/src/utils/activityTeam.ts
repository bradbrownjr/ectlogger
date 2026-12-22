// ========== ACTIVITY TEAM PAYLOAD ==========
// What a net or schedule save sends for its Team field. An untouched field,
// or a choice equal to the team already shown, sends nothing, so the server
// sees no change and checks no team permission. A null current team can also
// mean the viewer may not see the linked team (the read hides its name), and
// saving another field must leave that link alone.
export function activityTeamPayload(
  currentId: number | null | undefined,
  choice: number | null | undefined,
): { team_id?: number | null } {
  return choice === undefined || choice === (currentId ?? null) ? {} : { team_id: choice };
}

// Whether the net or schedule will have a team once saved, which Team only
// needs. A team only net always has one, so when the read shows no team the
// viewer just may not see its name.
export function activityHasTeam(
  currentId: number | null | undefined,
  choice: number | null | undefined,
  loadedTeamOnly: boolean,
): boolean {
  return choice === undefined ? currentId != null || loadedTeamOnly : choice !== null;
}
