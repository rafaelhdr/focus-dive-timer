import { useState } from 'react';
import { toast } from 'sonner';
import { useNavigate, Link } from 'react-router';
import { Button } from "@focusdive/ui";
import { Input } from '@/components/ui/input';
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from '@/components/ui/card';
import { Form, FormControl, FormField, FormItem, FormLabel, FormMessage } from '@/components/ui/form';
import { InputOTP, InputOTPGroup, InputOTPSlot } from '@/components/ui/input-otp';
import { Mail, ArrowRight, LoaderCircle, ArrowLeft } from 'lucide-react';
import { useForm } from 'react-hook-form';
import { rateLimitMessage, useRequestLoginToken, useVerifyLoginToken } from '@focusdive/auth';


type EmailFormValues = { email: string };
type VerificationFormValues = { token: string };

const Login = () => {
  const [currentStep, setCurrentStep] = useState<'email' | 'verification'>('email');
  const [email, setEmail] = useState('');
  const navigate = useNavigate();

  const emailForm = useForm<EmailFormValues>({
    defaultValues: { email: '' },
    mode: 'onSubmit',
  });

  const requestLoginToken = useRequestLoginToken();
  const verifyLoginToken = useVerifyLoginToken();

  const verificationForm = useForm<VerificationFormValues>({
    defaultValues: { token: '' },
    mode: 'onSubmit',
  });

  const onEmailSubmit = async (values: EmailFormValues) => {
    try {
      const res = await requestLoginToken.mutateAsync({
        body: {
          email: values.email,
        }
      });

      setEmail(values.email);
      setCurrentStep('verification');
      toast.success(res.message)
    } catch (e) {
      toast.error(rateLimitMessage(e) ?? 'Failed to request login code');
    }
  };

  const onVerificationSubmit = async (values: VerificationFormValues) => {
    try {
      await verifyLoginToken.mutateAsync({
        body: {
          email,
          token: values.token,
        }
      });

      navigate('/');
    } catch (e) {
      toast.error(rateLimitMessage(e) ?? 'Failed to verify code');
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center px-4 py-12">
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle>Sign in to Focus Dive</CardTitle>
          <CardDescription>
            {currentStep === 'email'
              ? 'Enter your email to receive a verification code'
              : `Enter the 6-digit code sent to ${email}`}
          </CardDescription>
        </CardHeader>
        <CardContent>
          {/* Email Form - visible when currentStep is 'email', hidden otherwise */}
          <div style={{ display: currentStep === 'email' ? 'block' : 'none' }}>
            <Form {...emailForm}>
              <form onSubmit={emailForm.handleSubmit(onEmailSubmit)} className="space-y-4">
                <FormField
                  control={emailForm.control}
                  name="email"
                  rules={{
                    required: 'Email is required',
                    pattern: {
                      value: /^[^\s@]+@[^\s@]+\.[^\s@]+$/,
                      message: 'Please enter a valid email address',
                    },
                  }}
                  render={({ field }) => (
                    <FormItem>
                      <FormLabel>Email</FormLabel>
                      <FormControl>
                        <div className="flex items-center">
                          <span className="bg-muted flex h-10 w-10 items-center justify-center rounded-l-md border border-r-0">
                            <Mail className="h-4 w-4" />
                          </span>
                          <Input
                            {...field}
                            placeholder="your@email.com"
                            className="rounded-l-none"
                            autoComplete="email"
                          />
                        </div>
                      </FormControl>
                      <FormMessage />
                    </FormItem>
                  )}
                />
                <Button
                  type="submit"
                  className="w-full"
                  disabled={requestLoginToken.isPending}
                >
                  {requestLoginToken.isPending ? (
                    <>
                      <LoaderCircle className="mr-2 h-4 w-4 animate-spin" />
                      Sending Code...
                    </>
                  ) : (
                    <>
                      Send Code
                      <ArrowRight className="ml-2 h-4 w-4" />
                    </>
                  )}
                </Button>
              </form>
            </Form>
          </div>

          {/* Verification Form - visible when currentStep is 'verification', hidden otherwise */}
          <div style={{ display: currentStep === 'verification' ? 'block' : 'none' }}>
            <Form {...verificationForm}>
              <form onSubmit={verificationForm.handleSubmit(onVerificationSubmit)} className="space-y-4">
                <FormField
                  control={verificationForm.control}
                  name="token"
                  rules={{
                    required: 'Verification code is required',
                    minLength: { value: 6, message: 'Verification code must be 6 digits' },
                    maxLength: { value: 6, message: 'Verification code must be 6 digits' },
                    pattern: { value: /^\d{6}$/, message: 'Verification code must be 6 digits' },
                  }}
                  render={({ field }) => (
                    <FormItem className="text-center">
                      <FormLabel className="text-center block">Verification Code</FormLabel>
                      <FormControl>
                        <div className="flex justify-center">
                          <InputOTP maxLength={6} {...field}>
                            <InputOTPGroup>
                              <InputOTPSlot index={0} />
                              <InputOTPSlot index={1} />
                              <InputOTPSlot index={2} />
                              <InputOTPSlot index={3} />
                              <InputOTPSlot index={4} />
                              <InputOTPSlot index={5} />
                            </InputOTPGroup>
                          </InputOTP>
                        </div>
                      </FormControl>
                      <FormMessage />
                    </FormItem>
                  )}
                />
                <Button
                  type="submit"
                  className="w-full"
                  disabled={verifyLoginToken.isPending}
                >
                  {verifyLoginToken.isPending ? (
                    <>
                      <LoaderCircle className="mr-2 h-4 w-4 animate-spin" />
                      Verifying...
                    </>
                  ) : (
                    'Verify & Log In'
                  )}
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  className="w-full"
                  onClick={() => setCurrentStep('email')}
                >
                  Use a different email address
                </Button>
              </form>
            </Form>
          </div>
        </CardContent>
        <CardFooter className="flex flex-col gap-4">
          <p className="text-sm text-muted-foreground">We'll create an account for you if you don't have one.</p>
          <Link to="/" className="w-full">
            <Button variant="outline" className="w-full">
              <ArrowLeft className="mr-2 h-4 w-4" />
              Back to Timer
            </Button>
          </Link>
        </CardFooter>
      </Card>
    </div>
  );
};

export default Login;
