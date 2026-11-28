import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/api/bus_api.dart';
import '../../../core/api/workspace_provider.dart';
import '../../../core/models/admin_driver_model.dart';
import '../../../core/models/analytics_model.dart';
import '../../../core/models/dispatch_model.dart';
import '../../../core/models/vehicle_location_model.dart';
import '../../../core/models/vehicle_model.dart';

final adminProvider = NotifierProvider<AdminController, AdminState>(
  AdminController.new,
);

class AdminState {
  const AdminState({
    required this.vehicles,
    required this.drivers,
    required this.locations,
    required this.dispatchDemands,
    required this.dispatchPlans,
    required this.analytics,
    required this.selectedAnalyticsPeriod,
    this.selectedVehicleId,
  });

  final List<VehicleModel> vehicles;
  final List<AdminDriverModel> drivers;
  final List<VehicleLocationModel> locations;
  final List<DispatchDemandModel> dispatchDemands;
  final List<DispatchPlanModel> dispatchPlans;
  final List<AdminAnalyticsSnapshot> analytics;
  final AnalyticsPeriod selectedAnalyticsPeriod;
  final String? selectedVehicleId;

  int get runningVehicleCount => _vehicleCount(VehicleStatus.running);
  int get idleVehicleCount => _vehicleCount(VehicleStatus.idle);
  int get maintenanceVehicleCount => _vehicleCount(VehicleStatus.maintenance);

  int _vehicleCount(VehicleStatus status) =>
      vehicles.where((vehicle) => vehicle.status == status).length;

  VehicleModel? vehicleById(String? id) =>
      vehicles.where((vehicle) => vehicle.id == id).firstOrNull;
  AdminDriverModel? driverById(String? id) =>
      drivers.where((driver) => driver.id == id).firstOrNull;
  AdminDriverModel? driverForVehicle(String id) =>
      drivers.where((driver) => driver.boundVehicleId == id).firstOrNull;

  VehicleLocationModel? get selectedLocation =>
      locations
          .where((location) => location.vehicleId == selectedVehicleId)
          .firstOrNull ??
      locations.firstOrNull;

  List<DispatchPlanModel> get pendingDispatchPlans =>
      dispatchPlans.where((plan) => !plan.isConfirmed).toList();
  int get pendingDemandPassengerCount =>
      dispatchDemands.fold(0, (total, demand) => total + demand.passengerCount);

  AdminAnalyticsSnapshot get selectedAnalytics => analytics.firstWhere(
    (snapshot) => snapshot.period == selectedAnalyticsPeriod,
    orElse: () => AdminAnalyticsSnapshot(
      period: selectedAnalyticsPeriod,
      totalPassengers: 0,
      totalRevenue: 0,
      vehicleUtilization: 0,
      trend: const [],
      routeRanking: const [],
    ),
  );
}

class AdminController extends Notifier<AdminState> {
  AnalyticsPeriod _period = AnalyticsPeriod.day;
  String? _vehicleId;

  @override
  AdminState build() {
    final data =
        ref.watch(workspaceProvider).value ?? const <String, dynamic>{};
    return AdminState(
      vehicles: decodeRows(
        data,
        'vehicles',
        (row) => VehicleModel(
          id: row['id'] as String,
          plateNo: row['plateNo'] as String,
          model: row['model'] as String,
          seatCount: row['seatCount'] as int,
          status: VehicleStatus.values.byName(row['status'] as String),
        ),
      ),
      drivers: decodeRows(
        data,
        'drivers',
        (row) => AdminDriverModel(
          id: row['id'] as String,
          name: row['name'] as String,
          phone: row['phone'] as String,
          licenseNo: row['licenseNo'] as String,
          boundVehicleId: row['boundVehicleId'] as String?,
        ),
      ),
      dispatchDemands: decodeRows(
        data,
        'demands',
        (row) => DispatchDemandModel(
          id: row['id'] as String,
          routeName: row['routeName'] as String,
          origin: row['origin'] as String,
          destination: row['destination'] as String,
          passengerCount: row['passengerCount'] as int,
          requiredSeats: row['requiredSeats'] as int,
          departureTime: decodeTime(row, 'departureTime'),
          status: DispatchDemandStatus.values.byName(row['status'] as String),
        ),
      ),
      dispatchPlans: decodeRows(
        data,
        'plans',
        (row) => DispatchPlanModel(
          id: row['id'] as String,
          demandId: row['demandId'] as String,
          routeName: row['routeName'] as String,
          vehicleId: row['vehicleId'] as String,
          driverId: row['driverId'] as String,
          passengerCount: row['passengerCount'] as int,
          departureTime: decodeTime(row, 'departureTime'),
          loadRate: (row['loadRate'] as num).toDouble(),
          isAiGenerated: row['isAiGenerated'] as bool,
          isConfirmed: row['isConfirmed'] as bool,
        ),
      ),
      locations: decodeRows(
        data,
        'locations',
        (row) => VehicleLocationModel(
          vehicleId: row['vehicleId'] as String,
          tripNo: row['tripNo'] as String,
          driverId: row['driverId'] as String,
          lat: (row['lat'] as num).toDouble(),
          lng: (row['lng'] as num).toDouble(),
          speed: (row['speed'] as num).toDouble(),
          updatedAt: decodeTime(row, 'updatedAt'),
        ),
      ),
      analytics: decodeRows(data, 'analytics', _analytics),
      selectedVehicleId: _vehicleId,
      selectedAnalyticsPeriod: _period,
    );
  }

  WorkspaceController get _workspace => ref.read(workspaceProvider.notifier);

  void selectVehicle(String id) {
    _vehicleId = id;
    ref.invalidateSelf();
  }

  void selectAnalyticsPeriod(AnalyticsPeriod period) {
    _period = period;
    ref.invalidateSelf();
  }

  Future<void> refresh() => _workspace.refresh();

  Future<ApiResult> saveVehicle({
    String? id,
    required String plateNo,
    required String model,
    required int seatCount,
    required VehicleStatus status,
  }) => _workspace.perform('save-vehicle', {
    'id': id,
    'plateNo': plateNo,
    'model': model,
    'seatCount': seatCount,
    'status': status.value,
  });

  Future<ApiResult> deleteVehicle(String id) =>
      _workspace.perform('delete-vehicle', {'id': id});

  Future<ApiResult> saveDriver({
    String? id,
    required String name,
    required String phone,
    required String licenseNo,
    String? boundVehicleId,
  }) => _workspace.perform('save-driver', {
    'id': id,
    'name': name,
    'phone': phone,
    'licenseNo': licenseNo,
    'vehicleId': boundVehicleId,
  });

  Future<ApiResult> deleteDriver(String id) =>
      _workspace.perform('delete-driver', {'id': id});
  Future<ApiResult> generateAiDispatchPlans() =>
      _workspace.perform('dispatch-ai');
  Future<ApiResult> confirmDispatchPlan(String id) =>
      _workspace.perform('confirm-plan', {'id': id});

  Future<ApiResult> createManualDispatchPlan({
    required String demandId,
    required String vehicleId,
    required String driverId,
  }) => _workspace.perform('manual-plan', {
    'tripId': demandId,
    'vehicleId': vehicleId,
    'driverId': driverId,
  });
}

AdminAnalyticsSnapshot _analytics(Json row) => AdminAnalyticsSnapshot(
  period: AnalyticsPeriod.values.byName(row['period'] as String),
  totalPassengers: row['totalPassengers'] as int,
  totalRevenue: (row['totalRevenue'] as num).toDouble(),
  vehicleUtilization: (row['vehicleUtilization'] as num).toDouble(),
  trend: decodeRows(
    row,
    'trend',
    (point) => TrendPointModel(
      label: point['label'] as String,
      passengers: point['passengers'] as int,
      revenue: (point['revenue'] as num).toDouble(),
    ),
  ),
  routeRanking: decodeRows(
    row,
    'routeRanking',
    (route) => RouteAnalyticsModel(
      routeName: route['routeName'] as String,
      passengers: route['passengers'] as int,
      revenue: (route['revenue'] as num).toDouble(),
      vehicleUtilization: (route['vehicleUtilization'] as num).toDouble(),
    ),
  ),
);
