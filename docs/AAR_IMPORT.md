# AAR to Auctor import adapter

Auctor accepts a compiler-validated Agent Authority Record (AAR) JSON output as an import source. The AAR is generated locally using the separate AAR CLI, which compiles Salesforce Agent Script with the pinned Salesforce Agentforce compiler and fails closed on compiler errors.

Auctor does not upload or compile the original Salesforce .agent source. The user runs AAR locally, then imports the resulting JSON record. The browser recognises the AAR record shape and maps only neutral capability facts into Auctor's strict sanitised snapshot.

Mapped facts include action count, subagent count, LLM versus fixed-logic invocation, availability-condition presence, LLM-populated input count, user-confirmation requirement, hand-off action count and whether any outbound route is configured. Raw action targets, agent identifiers, file names, input names, expressions and source fingerprints are not forwarded.

The adapter checks the record type, AAR rules version, summary fields and consistency between executable action count and action list length. It does not cryptographically authenticate the AAR JSON. A user can alter a JSON file, and a valid AAR record does not prove that the reviewed export is the deployed runtime configuration. The Auctor receipt attests to the sanitised assessment it received, not to source authenticity.

Malformed or incomplete AAR records are not treated as complete inventories. The existing generic JSON importer remains available for other snapshots, with unknown fields remaining unknown.
