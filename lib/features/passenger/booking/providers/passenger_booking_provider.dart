import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/api/bus_api.dart';
import '../../../../core/api/workspace_provider.dart';
import '../../../../core/models/app_notification_model.dart';
import '../../../../core/models/booking_model.dart';
import '../../../../core/models/payment_model.dart';
import '../../../../core/models/trip_model.dart';

final passengerBookingProvider =
    NotifierProvider<PassengerBookingController, PassengerBookingState>(
      PassengerBookingController.new,
    );

final notificationProvider = Provider<List<AppNotificationModel>>((ref) {
  final data = ref.watch(workspaceProvider).value ?? const <String, dynamic>{};
  return decodeRows(
    data,
    'notifications',
    (row) => AppNotificationModel(
      id: row['id'] as String,
      title: row['title'] as String,
      message: row['message'] as String,
      type: AppNotificationType.values.byName(row['type'] as String),
      createdAt: decodeTime(row, 'createdAt'),
      isRead: row['isRead'] as bool,
    ),
  );
});

class PassengerBookingState {
  const PassengerBookingState({required this.trips, required this.bookings});

  final List<TripModel> trips;
  final List<BookingModel> bookings;

  List<BookingModel> bookingsForUser(String userId, {BookingStatus? status}) =>
      bookings
          .where(
            (booking) =>
                booking.userId == userId &&
                (status == null || booking.status == status),
          )
          .toList();

  TripModel tripById(String tripId) =>
      trips.firstWhere((trip) => trip.id == tripId);

  int remainingSeatsForTrip(String tripId) {
    final trip = tripById(tripId);
    return trip.totalSeats - trip.occupiedSeats.length;
  }

  List<int> availableSeatsForTrip(String tripId) {
    final trip = tripById(tripId);
    final occupied = trip.occupiedSeats.toSet();
    return [
      for (var seat = 1; seat <= trip.totalSeats; seat++)
        if (!occupied.contains(seat)) seat,
    ];
  }

  bool hasActiveBooking({required String userId, required String tripId}) =>
      bookings.any(
        (booking) =>
            booking.userId == userId &&
            booking.tripId == tripId &&
            booking.isActive,
      );

  int unpaidBookingCountForUser(String userId) => bookings
      .where((booking) => booking.userId == userId && booking.canPay)
      .length;

  List<BookingModel> creditRecordsForUser(String userId) => bookings
      .where((booking) => booking.userId == userId && booking.creditPenalty > 0)
      .toList();
}

class PassengerBookingController extends Notifier<PassengerBookingState> {
  @override
  PassengerBookingState build() {
    final data =
        ref.watch(workspaceProvider).value ?? const <String, dynamic>{};
    return PassengerBookingState(
      trips: decodeRows(
        data,
        'trips',
        (row) => TripModel(
          id: row['id'] as String,
          routeName: row['routeName'] as String,
          origin: row['origin'] as String,
          destination: row['destination'] as String,
          departureTime: decodeTime(row, 'departureTime'),
          totalSeats: row['totalSeats'] as int,
          occupiedSeats: (row['occupiedSeats'] as List).cast<int>(),
          fare: (row['fare'] as num).toDouble(),
          status: TripStatus.values.byName(row['status'] as String),
        ),
      ),
      bookings: decodeRows(
        data,
        'bookings',
        (row) => BookingModel(
          id: row['id'] as String,
          userId: row['userId'] as String,
          tripId: row['tripId'] as String,
          seatNo: row['seatNo'] as int,
          status: BookingStatus.values.byName(row['status'] as String),
          fare: (row['fare'] as num).toDouble(),
          createdAt: decodeTime(row, 'createdAt'),
          cancelledAt: row['cancelledAt'] == null
              ? null
              : decodeTime(row, 'cancelledAt'),
          creditPenalty: row['creditPenalty'] as int,
          paymentStatus: BookingPaymentStatus.values.byName(
            row['paymentStatus'] as String,
          ),
          paymentMethod: row['paymentMethod'] == null
              ? null
              : PaymentMethod.values.byName(row['paymentMethod'] as String),
        ),
      ),
    );
  }

  WorkspaceController get _workspace => ref.read(workspaceProvider.notifier);

  Future<ApiResult> createBooking({
    required String tripId,
    required int seatNo,
  }) => _workspace.perform('book', {'tripId': tripId, 'seatNo': seatNo});

  Future<ApiResult> cancelBooking(String bookingId) =>
      _workspace.perform('cancel', {'bookingId': bookingId});

  Future<ApiResult> payBooking({
    required String bookingId,
    required PaymentMethod method,
  }) => _workspace.perform('pay', {
    'bookingId': bookingId,
    'method': method.value,
  });
}
