// Icon font loader. @react-native-vector-icons ships its .ttf files and loads them
// natively on dev/prod builds; under Expo Go and web we register the font with
// expo-font so glyphs never render as boxes while the dynamic loader warms up.
// Usage: const [loaded, error] = useIconFonts();

import { useFonts } from "expo-font";

export const useIconFonts = (): readonly [boolean, Error | null] =>
  useFonts({
    Ionicons: require("@react-native-vector-icons/ionicons/fonts/Ionicons.ttf"),
  });
