from django.db import models
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin


class UserManager(BaseUserManager):

    def create_user(self, first_name, last_name, email, username, password, phone, birthday, national_id=None):
        if not email:
            raise ValueError('Email is required')
        email = self.normalize_email(email)
        new_user = self.model(
            first_name=first_name,
            last_name=last_name,
            email=email,
            username=username,
            phone=phone,
            national_id=national_id,
            birthday=birthday,
        )
        new_user.set_password(password)
        new_user.save(using=self._db)
        return new_user

    def create_superuser(self, first_name, last_name, email, username, password, phone, birthday, national_id=None):
        new_superuser = self.create_user(
            first_name, last_name, email, username, password, phone, birthday, national_id
        )
        new_superuser.is_staff = True
        new_superuser.is_superuser = True
        new_superuser.save(using=self._db)
        return new_superuser


class User(AbstractBaseUser, PermissionsMixin):
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=11)
    birthday = models.DateField()
    national_id = models.CharField(max_length=10, blank=True, null=True)
    username = models.CharField(max_length=100)
    last_login = models.DateTimeField(auto_now=True)
    date_join = models.DateField(auto_now_add=True)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    is_superuser = models.BooleanField(default=False)
    ROLE_CHOICES = [
        ('customer', 'مشتری'),
        ('manager', 'مدیر'),
    ]
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='customer', verbose_name="نقش")

    REQUIRED_FIELDS = ['first_name', 'last_name', 'phone', 'username', 'birthday']
    USERNAME_FIELD = 'email'

    @property
    def is_manager(self):
        return self.role == 'manager' or self.is_staff or self.is_superuser

    objects = UserManager()

    def __str__(self):
        return self.email

    def get_full_name(self):
        return f'{self.first_name} {self.last_name}'.strip()


class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.PROTECT, related_name='profile')
    image = models.ImageField(upload_to='images/profile', blank=True, null=True)
    address = models.TextField(blank=True)

    def __str__(self):
        return f'{self.user.first_name}-{self.user.last_name}'                                                                                