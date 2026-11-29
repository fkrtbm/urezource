/* eslint-disable import/namespace -- the linter can't read expo-splash-screen's exports; they exist at runtime */
import { useEffect, useRef, useState } from "react";
import { Animated, Easing, StyleSheet, useWindowDimensions } from "react-native";
import * as SplashScreen from "expo-splash-screen";

const LOGO = require("../assets/images/splash-image.png");
export const SPLASH_LOGO_SIZE = 200; // keep equal to expo-splash-screen imageWidth in app.json for a seamless hand-off

/**
 * Full-screen intro (YouTube-style): picks up exactly where the native splash leaves off,
 * gives a quick "pulse", then zooms the logo through the screen while fading into the app (~0.75s).
 */
export function AnimatedSplash({ ready }: { ready: boolean }) {
  const { width, height } = useWindowDimensions();
  const scale = useRef(new Animated.Value(1)).current;
  const opacity = useRef(new Animated.Value(1)).current;
  const [mounted, setMounted] = useState(false);
  const [done, setDone] = useState(false);

  useEffect(() => {
    if (!ready || !mounted) return;
    SplashScreen.hideAsync().catch(() => {});
    const zoomTo = (Math.max(width, height) / SPLASH_LOGO_SIZE) * 2.2;
    Animated.sequence([
      Animated.delay(120),
      Animated.timing(scale, { toValue: 0.88, duration: 160, easing: Easing.out(Easing.quad), useNativeDriver: true }),
      Animated.parallel([
        Animated.timing(scale, { toValue: zoomTo, duration: 460, easing: Easing.in(Easing.cubic), useNativeDriver: true }),
        Animated.timing(opacity, { toValue: 0, duration: 340, delay: 140, easing: Easing.in(Easing.quad), useNativeDriver: true }),
      ]),
    ]).start(() => setDone(true));
  }, [ready, mounted, width, height, scale, opacity]);

  if (done) return null;
  return (
    <Animated.View
      pointerEvents="none"
      onLayout={() => setMounted(true)}
      style={[styles.wrap, { width, height, opacity }]}
      testID="animated-splash"
    >
      <Animated.Image source={LOGO} resizeMode="contain"
        style={{ width: SPLASH_LOGO_SIZE, height: SPLASH_LOGO_SIZE, transform: [{ scale }] }} />
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  // Brand splash is pure black in every theme (matches the native splash + logo background)
  wrap: {
    position: "absolute", top: 0, left: 0, backgroundColor: "#000000",
    alignItems: "center", justifyContent: "center", zIndex: 9999, elevation: 9999,
  },
});
