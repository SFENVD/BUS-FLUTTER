enum PaymentMethod {
  wechat('wechat', '微信支付'),
  alipay('alipay', '支付宝');

  const PaymentMethod(this.value, this.label);

  final String value;
  final String label;
}
