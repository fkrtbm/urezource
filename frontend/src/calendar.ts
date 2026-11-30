import { Platform } from "react-native";
import { createEventInCalendarAsync } from "expo-calendar/legacy";

export const canAddToCalendar = Platform.OS !== "web";

/** Opens the phone's own "new event" screen with the booking filled in; the student taps Save there. No calendar permission needed. */
export async function addBookingToCalendar(b: any, isCustomer: boolean) {
  const allDay = !b.scheduled_at; // rentals run over whole days
  const startDate = new Date(allDay ? `${b.start_date}T00:00:00` : `${b.scheduled_at}:00`);
  const endDate = allDay ? new Date(`${b.end_date}T23:59:00`) : new Date(startDate.getTime() + (b.slot_minutes || 60) * 60000);
  await createEventInCalendarAsync({
    title: `uRezource: ${b.listing_title}`,
    startDate, endDate, allDay,
    location: b.listing_location || undefined,
    notes: [
      `${isCustomer ? "With" : "For"} ${isCustomer ? b.provider_name : b.customer_name}`,
      b.listing_location ? `Where: ${b.listing_location}` : "Agree a safe, public campus meetup spot in the uRezource chat.",
      b.notes ? `Notes: ${b.notes}` : "",
    ].filter(Boolean).join("\n"),
  });
}
