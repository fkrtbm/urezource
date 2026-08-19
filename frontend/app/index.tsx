import { useEffect } from "react";
import { View, ActivityIndicator } from "react-native";
import { useRouter } from "expo-router";
import { authStore } from "@/src/api";
import { theme } from "@/src/theme";

export default function Index() {
  const router = useRouter();

  useEffect(() => {
    (async () => {
      const token = await authStore.getToken();
      const onboarded = await authStore.isOnboarded();
      if (token) {
        router.replace("/(app)/(tabs)/explore");
      } else if (onboarded) {
        router.replace("/(auth)/login");
      } else {
        router.replace("/(auth)/welcome");
      }
    })();
  }, []);

  return (
    <View style={{ flex: 1, alignItems: "center", justifyContent: "center", backgroundColor: theme.colors.surface }}>
      <ActivityIndicator color={theme.colors.brandPrimary} size="large" />
    </View>
  );
}
