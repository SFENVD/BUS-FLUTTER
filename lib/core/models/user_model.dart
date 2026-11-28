import 'user_role.dart';

class UserModel {
  const UserModel({
    required this.id,
    required this.name,
    required this.phone,
    required this.creditScore,
    required this.role,
  });

  final String id;
  final String name;
  final String phone;
  final int creditScore;
  final UserRole role;

  factory UserModel.fromJson(Map<String, dynamic> value) {
    return UserModel(
      id: value['id'] as String,
      name: value['name'] as String,
      phone: value['phone'] as String,
      creditScore: value['creditScore'] as int,
      role: UserRole.fromValue(value['role'] as String),
    );
  }
}
