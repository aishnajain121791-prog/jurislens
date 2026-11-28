export interface HealthStatusResponse {
  status: "ok";
  service: string;
  version: string;
  environment: string;
  timestamp: string;
  disclaimer: string;
}

export type ConnectionState = "checking" | "connected" | "disconnected";
