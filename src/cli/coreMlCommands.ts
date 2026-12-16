import type { Logger } from "pino";

import { createCoreMlService } from "../composition/coreml.js";
import { CORE_ML_TOOL_CONTRACTS } from "../contracts/coreml/coreMlToolContracts.js";
import { contractNamed } from "./contractCliDescription.js";
import { registerContractCommand } from "./contractCommand.js";
import { deliverWithService } from "./contractCommandRunners.js";
import type { CliInstance } from "./types.js";

/** Resolve caller paths and inspect compiled Core ML model metadata through the shared workflow. */
export const registerCoreMlCommands = (
  cli: CliInstance,
  logger: Logger,
): void => {
  registerContractCommand(
    cli,
    logger,
    contractNamed(CORE_ML_TOOL_CONTRACTS, "inspect_coreml_model"),
    {
      description:
        "Inspect a compiled Core ML model's declared metadata without loading the model",
      positionals: ["path"],
      callerPaths: ["path"],
      fields: {
        path: {
          description: "Compiled .mlmodelc model directory",
        },
      },
    },
    deliverWithService(createCoreMlService, "coreml-metadata"),
  );
};
