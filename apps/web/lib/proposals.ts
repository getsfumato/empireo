import type { ProposalOut } from "./api";

/** A proposal's workflow state is not a verdict. Verdigris and ochre stay on integrity, authenticity, and the
 * block verdicts of a plan (`validated`, `contradicted`, `pending_review`, `rejected`). */
export function stateKind(state: ProposalOut["state"]): "" {
  switch (state) {
    case "open":
    case "planning":
    case "planned":
    case "blocked":
    case "merged":
    case "closed":
    case "failed":
      return "";
  }
}
