import * as ImagePicker from "expo-image-picker";

const how: ImagePicker.ImagePickerOptions = { mediaTypes: ["images"], quality: 0.7, exif: false };

/** A picture from the camera or the gallery. A string: why not. Null: you changed your mind. */
export async function takePhoto(from: "camera" | "gallery"): Promise<{ uri: string } | string | null> {
  if (from === "camera" && !(await ImagePicker.requestCameraPermissionsAsync()).granted) {
    return "lastseen may not use the camera. Allow it in the phone's settings, or choose a picture you have.";
  }
  const r = from === "camera" ? await ImagePicker.launchCameraAsync(how) : await ImagePicker.launchImageLibraryAsync(how);
  return r.canceled || !r.assets[0] ? null : { uri: r.assets[0].uri };
}
