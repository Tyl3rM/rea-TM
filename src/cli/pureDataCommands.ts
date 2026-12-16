import type { Logger } from "pino";

import { createPureDataService } from "../composition/puredata.js";
import { PURE_DATA_TOOL_CONTRACTS } from "../contracts/puredata/pureDataToolContracts.js";
import { contractNamed } from "./contractCliDescription.js";
import { registerContractCommand } from "./contractCommand.js";
import { deliverWithService } from "./contractCommandRunners.js";
import type { CliInstance } from "./types.js";

/** Resolve caller paths and inspect a Pure Data patch's structure through the shared workflow. */
export const registerPureDataCommands = (
  cli: CliInstance,
  logger: Logger,
): void => {
  registerContractCommand(
    cli,
    logger,
    contractNamed(PURE_DATA_TOOL_CONTRACTS, "inspect_puredata"),
    {
      description:
        "Inspect a Pure Data patch's structure and send/receive control symbols without evaluating it",
      positionals: ["path"],
      callerPaths: ["path"],
      fields: {
        path: {
          description: "Pure Data .pd patch file",
        },
      },
    },
    deliverWithService(createPureDataService, "puredata-reader"),
  );
};
