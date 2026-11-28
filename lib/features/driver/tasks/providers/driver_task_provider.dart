import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../core/api/bus_api.dart';
import '../../../../core/api/workspace_provider.dart';
import '../../../../core/models/driver_task_model.dart';
import '../../../../core/models/location_update.dart';

final driverTaskProvider =
    NotifierProvider<DriverTaskController, DriverTaskState>(
      DriverTaskController.new,
    );

class DriverTaskState {
  const DriverTaskState({
    required this.tasks,
    required this.stats,
    required this.selectedStatsPeriod,
    required this.locationUpdates,
    required this.activeTaskId,
  });

  final List<DriverTaskModel> tasks;
  final List<DriverStats> stats;
  final String selectedStatsPeriod;
  final List<LocationUpdate> locationUpdates;
  final String? activeTaskId;

  DriverTaskModel? get activeTask =>
      tasks.where((task) => task.id == activeTaskId).firstOrNull;
  LocationUpdate? get latestLocation => locationUpdates.firstOrNull;
  int get pendingTaskCount =>
      tasks.where((task) => task.status == DriverTaskStatus.pending).length;
  int get todayPassengerCount {
    final now = DateTime.now();
    return tasks
        .where(
          (task) =>
              task.departureTime.year == now.year &&
              task.departureTime.month == now.month &&
              task.departureTime.day == now.day,
        )
        .fold(0, (total, task) => total + task.passengers.length);
  }

  DriverStats get selectedStats => stats.firstWhere(
    (stat) => stat.period == selectedStatsPeriod,
    orElse: () => DriverStats(
      period: selectedStatsPeriod,
      totalTrips: 0,
      totalPassengers: 0,
      totalDistance: 0,
      onTimeRate: 0,
    ),
  );
}

class DriverTaskController extends Notifier<DriverTaskState> {
  String _period = '日';

  @override
  DriverTaskState build() =>
      _decode(ref.watch(workspaceProvider).value ?? const <String, dynamic>{});

  DriverTaskState _decode(Json data) => DriverTaskState(
    tasks: decodeRows(
      data,
      'tasks',
      (row) => DriverTaskModel(
        id: row['id'] as String,
        tripNo: row['tripNo'] as String,
        routeName: row['routeName'] as String,
        origin: row['origin'] as String,
        destination: row['destination'] as String,
        vehicleId: row['vehicleId'] as String,
        driverId: row['driverId'] as String,
        plateNo: row['plateNo'] as String,
        departureTime: decodeTime(row, 'departureTime'),
        distanceKm: (row['distanceKm'] as num).toDouble(),
        status: DriverTaskStatus.values.byName(row['status'] as String),
        passengers: decodeRows(
          row,
          'passengers',
          (passenger) => PassengerPickup(
            name: passenger['name'] as String,
            phoneSuffix: passenger['phoneSuffix'] as String,
            pickupPoint: passenger['pickupPoint'] as String,
            seatNo: passenger['seatNo'] as int,
          ),
        ),
      ),
    ),
    stats: decodeRows(
      data,
      'stats',
      (row) => DriverStats(
        period: row['period'] as String,
        totalTrips: row['totalTrips'] as int,
        totalPassengers: row['totalPassengers'] as int,
        totalDistance: (row['totalDistance'] as num).toDouble(),
        onTimeRate: (row['onTimeRate'] as num).toDouble(),
      ),
    ),
    selectedStatsPeriod: _period,
    activeTaskId: data['activeTaskId'] as String?,
    locationUpdates: decodeRows(
      data,
      'locations',
      (row) => LocationUpdate(
        vehicleId: row['vehicleId'] as String,
        lat: (row['lat'] as num).toDouble(),
        lng: (row['lng'] as num).toDouble(),
        speed: (row['speed'] as num).toDouble(),
        timestamp: decodeTime(row, 'timestamp'),
      ),
    ),
  );

  void selectStatsPeriod(String period) {
    _period = period;
    ref.invalidateSelf();
  }

  WorkspaceController get _workspace => ref.read(workspaceProvider.notifier);
  Future<ApiResult> startTask(String id) =>
      _workspace.perform('start-trip', {'id': id});
  Future<ApiResult> completeActiveTask() => _workspace.perform('complete-trip');
  Future<ApiResult> simulateNextLocationReport() =>
      _workspace.perform('simulate-location');
}
