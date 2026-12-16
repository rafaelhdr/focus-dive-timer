import { useEffect, useMemo, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { fdApi, fdKeys } from "@focusdive/api-client";
import { useAuthStore } from "@focusdive/auth";
import { clearSlackOAuthState, matchesSlackOAuthState } from "@/utils/slackOAuthState";

type SlackConnectStatus = "loading" | "success" | "error";

type UseSlackConnectCallbackResult = {
  status: SlackConnectStatus;
  message: string;
  isLoading: boolean;
  isSuccess: boolean;
  isError: boolean;
};

export function useSlackConnect() {
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  const queryClient = useQueryClient();
  const hasTriggeredRef = useRef(false);

  const searchParams = useMemo(
    () => new URLSearchParams(window.location.search),
    [],
  );

  const code = searchParams.get("code");
  const state = searchParams.get("state");
  const oauthError = searchParams.get("error");
  // Read once on mount: the effect below clears the stored state after using it.
  const [isStateValid] = useState(() => matchesSlackOAuthState(state));

  const mutation = fdApi.useMutation(
    "post",
    "/v1/integrations/slack/connect",
    {
      onSuccess: async () => {
        await queryClient.invalidateQueries({
          queryKey: fdKeys.slackStatus(),
        });
      },
    },
  );

  useEffect(() => {
    if (!isAuthenticated) return;
    if (oauthError) return;
    if (!code || !state || !isStateValid) return;
    if (hasTriggeredRef.current) return;

    hasTriggeredRef.current = true;
    clearSlackOAuthState();
    mutation.mutate({
      body: { code, state },
    });
  }, [code, state, isStateValid, oauthError, isAuthenticated, mutation]);

  if (oauthError) {
    return {
      status: "error",
      message: "Failed to connect to Slack.",
      isLoading: false,
      isSuccess: false,
      isError: true,
    } satisfies UseSlackConnectCallbackResult;
  }

  if (!code) {
    return {
      status: "error",
      message: "No authorization code provided.",
      isLoading: false,
      isSuccess: false,
      isError: true,
    } satisfies UseSlackConnectCallbackResult;
  }

  if (!isStateValid) {
    return {
      status: "error",
      message: "This Slack link was not started from this browser tab. Please connect again from Integrations.",
      isLoading: false,
      isSuccess: false,
      isError: true,
    } satisfies UseSlackConnectCallbackResult;
  }

  if (!isAuthenticated || mutation.isPending) {
    return {
      status: "loading",
      message: "Connecting to Slack...",
      isLoading: true,
      isSuccess: false,
      isError: false,
    } satisfies UseSlackConnectCallbackResult;
  }

  if (mutation.isError) {
    return {
      status: "error",
      message: "An error occurred while connecting to Slack.",
      isLoading: false,
      isSuccess: false,
      isError: true,
    } satisfies UseSlackConnectCallbackResult;
  }

  if (mutation.isSuccess) {
    return {
      status: "success",
      message: "Successfully connected to Slack!",
      isLoading: false,
      isSuccess: true,
      isError: false,
    } satisfies UseSlackConnectCallbackResult;
  }

  return {
    status: "loading",
    message: "Connecting to Slack...",
    isLoading: true,
    isSuccess: false,
    isError: false,
  } satisfies UseSlackConnectCallbackResult;
}
