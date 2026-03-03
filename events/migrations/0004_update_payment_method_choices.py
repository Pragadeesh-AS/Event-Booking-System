# Generated manually to update payment method choices

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('events', '0003_auto_20250531_2058'),
    ]

    operations = [
        migrations.AlterField(
            model_name='booking',
            name='payment_method',
            field=models.CharField(
                blank=True,
                choices=[
                    ('upi_id', 'UPI ID'),
                    ('scanner', 'QR Scanner'),
                    ('card', 'Credit/Debit Card'),
                    ('upi', 'UPI'),
                    ('net_banking', 'Net Banking'),
                    ('wallet', 'Digital Wallet'),
                    ('cash', 'Cash')
                ],
                max_length=20,
                null=True,
                verbose_name='payment method'
            ),
        ),
    ]
