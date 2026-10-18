import { Stack } from "expo-router";
export default function AppLayout() {
  return (
    <Stack screenOptions={{ headerShown: false }}>
      <Stack.Screen name="(tabs)" />
      <Stack.Screen name="create-listing" options={{ presentation: "modal" }} />
      <Stack.Screen name="create-guide" options={{ presentation: "modal" }} />
      <Stack.Screen name="guide/[id]" />
      <Stack.Screen name="user/[id]" />
      <Stack.Screen name="my-listings" />
      <Stack.Screen name="saved" />
      <Stack.Screen name="ai-search" options={{ presentation: "modal" }} />
      <Stack.Screen name="conversation/[id]" />
      <Stack.Screen name="booking/[id]" />
      <Stack.Screen name="settings" />
      <Stack.Screen name="admin" />
      <Stack.Screen name="notifications" />
      <Stack.Screen name="leaderboard" />
    </Stack>
  );
}
