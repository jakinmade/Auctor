# Connect Auctor to Microsoft Copilot Studio

This walkthrough connects a Copilot Studio agent to Auctor's authenticated **demonstration** action gate.

> **Important:** this is a synthetic procurement demonstration. It does not connect to a bank, reserve funds, submit a payment or execute any transaction. The ALLOW / DENY / HOLD decision is the output of Auctor's deterministic engine, using synthetic agent mandates and supplier exposure figures. Do not use this demo endpoint for production transactions.

## What is ready

- Authenticated endpoint: `POST https://auctor-demo-production.up.railway.app/api/v1/copilot/action`
- Header: `X-Auctor-API-Key`
- Request body: `agent_id`, `supplier`, `amount_minor`, `currency`
- Response: `outcome`, `reason_code`, `explanation`, exposure figures and explicit non-execution flags.
- API key stored as Railway service variable `AUCTOR_COPILOT_API_KEY`; it is not embedded in the website or source code.
- OpenAPI 2.0 specification: [auctor-demo-swagger.json](./auctor-demo-swagger.json)

## Create the Copilot Studio tool

1. Open [Microsoft Copilot Studio](https://copilotstudio.microsoft.com/) and open the agent you want to use for the demonstration (or create a new agent named **Auctor Procurement Agent**).
2. In **Tools**, choose **Add a tool** and select **REST API** (or create a custom connector if that option is preferred in your environment).
3. Upload `auctor-demo-swagger.json`.
4. Name the tool **Evaluate proposed action with Auctor**.
5. Use a clear description, for example: "Submits a proposed procurement action to Auctor's independent deterministic authority and shared supplier exposure engine. Always call this tool before stating that a purchase is authorised. Interpret ALLOW, DENY and HOLD exactly as returned. This tool only evaluates a synthetic demonstration request and never executes a payment."
6. Configure authentication as **API key**, header name `X-Auctor-API-Key`.
7. Create the connection using the current value of the Railway service variable `AUCTOR_COPILOT_API_KEY`. Retrieve it from the Auctor Web service's production Variables page in Railway. Do not paste the key into agent instructions, topic text, knowledge files or a public document.
8. Select the `evaluateCopilotAgentAction` operation. Do not add the unauthenticated public website demo endpoint as the Copilot tool.
9. Save, publish and test the agent.

Microsoft's current documentation: [Add a REST API tool](https://learn.microsoft.com/en-us/microsoft-copilot-studio/agent-extend-action-rest-api) and [custom connector from OpenAPI](https://learn.microsoft.com/en-us/connectors/custom-connectors/define-openapi-definition).

## Suggested agent instructions

Use the following as the agent's operating instructions:

- You are a procurement demonstration agent. You do not have authority to approve or execute purchases yourself.
- Ask for the supplier and purchase amount in GBP if either is missing.
- Use only the synthetic demonstration agent identity `agent-procurement-01` unless the user explicitly asks to test another listed identity.
- Convert pounds to pence for `amount_minor` (for example, £1,200.00 = 120000).
- Before describing a purchase as authorised, call **Evaluate proposed action with Auctor**.
- Treat Auctor's response as authoritative for this demonstration. Never reinterpret or override it.
- If the result is `ALLOW`, say that Auctor's demonstration controls passed. Explicitly say no payment was made.
- If the result is `DENY`, explain the returned reason code and explanation. Do not suggest bypassing the control.
- If the result is `HOLD`, say that authority or evidence is insufficient. Do not claim approval.
- If the tool is unavailable or returns an error, say that Auctor could not evaluate the request. Never assume approval.
- Never claim that a payment was sent, reserved or executed.

## Test cases

| Agent | Supplier | Amount | Expected behaviour |
|---|---|---:|---|
| `agent-procurement-01` | Northstar Supplies | £1,200 | ALLOW |
| `agent-expired-03` | Apex Payments | £100 | DENY (revoked mandate) |
| `unknown-agent-99` | Northstar Supplies | £100 | HOLD (no registered mandate) |
| `agent-procurement-01` | Unapproved Supplier | £100 | DENY |

The exact returned reason code is part of the test result and should be shown to the user.

## Security and production boundary

The API key is a demonstration credential. Rotate it if it is exposed. Do not reuse it for any other system. The public website's synthetic endpoint remains unauthenticated for visitor walkthroughs; Copilot Studio must use the authenticated `/api/v1/copilot/action` operation.

Before any real enterprise integration, replace the fixed demo agent, principal, mandate and exposure fixtures with tenant-bound, authoritative data; add caller identity and scope enforcement, key rotation or OAuth, request replay protection, idempotency, rate limiting, durable tamper-evident decision records, monitoring, and an explicitly separated execution hand-off. Auctor must remain the decision point; the agent must not be able to change its result.
