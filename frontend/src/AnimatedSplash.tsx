import { useEffect, useRef, useState } from "react";
import { Animated, Easing, StyleSheet } from "react-native";

const LOGO = require("../assets/images/splash-image.png");

/** JS overlay that matches the native splash (logo on black), then gently scales + fades into the app. */
export function AnimatedSplash({ ready }: { ready: boolean }) {
  const opacity = useRef(new Animated.Value(1)).current;
  const scale = useRef(new Animated.Value(1)).current;
  const [done, setDone] = useState(false);

  useEffect(() => {
    if (!ready) return;
    Animated.parallel([
      Animated.timing(opacity, { toValue: 0, duration: 700, delay: 350, easing: Easing.out(Easing.cubic), useNativeDriver: true }),
      Animated.timing(scale, { toValue: 1.12, duration: 1050, easing: Easing.out(Easing.cubic), useNativeDriver: true }),
    ]).start(() => setDone(true));
  }, [ready, opacity, scale]);

  if (done) return null;
  return (
    <Animated.View pointerEvents="none" style={[styles.wrap, { opacity }]} testID="animated-splash">
      <Animated.Image source={LOGO} style={[styles.logo, { transform: [{ scale }] }]} resizeMode="contain" />
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  // Brand splash background is pure black in both themes (matches native splash config)
  wrap: { ...StyleSheet.absoluteFillObject, backgroundColor: "#000000", alignItems: "center", justifyContent: "center", zIndex: 2000 },
  logo: { width: 240, height: 240 },
});
